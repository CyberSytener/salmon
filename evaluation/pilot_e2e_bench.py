"""SAL-015 / SAL-016 / SAL-024: Deterministic E2E Pilot Benchmark (1,000 docs, 2 workspaces, 100 questions).

Ingests 500 synthetic accounting documents into `client-nordic-500` and 500 into `client-arctic-500`
(Contracts, Invoices, Payments, Counterparties, and 20 superseding invoice revisions),
then evaluates:
- FTS-only baseline vs Salmon Hybrid Retrieval (Recall@10 & Source Precision)
- Exact Decimal multi-currency financial computations (no currency mixing, no double-counting)
- End-to-End NDA Privacy Gateway orchestration (prepare -> execute -> grounded check -> rehydrate)
- Cross-tenant isolation and zero prohibited wire disclosures
- p50 / p95 latencies
"""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import random
import re
import statistics
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]
REDACTOR_DIR = ROOT / "outputs" / "redactor"
if str(REDACTOR_DIR) not in sys.path:
    sys.path.insert(0, str(REDACTOR_DIR))

import hub
import security

REF_DATE = "2026-12-25"


def _make_valid_orgnr(seed_num: int) -> str:
    base_num = 91000000 + (seed_num % 8000000)
    weights = [3, 2, 7, 6, 5, 4, 3, 2]
    while True:
        s = f"{base_num:08d}"
        rem = sum(int(a) * b for a, b in zip(s, weights)) % 11
        chk = 0 if rem == 0 else (11 - rem)
        if chk < 10:
            return s + str(chk)
        base_num += 1


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)


def _fts_only_search(vault: hub.KnowledgeHub, query: str, workspace_id: str, limit: int = 10) -> list[int]:
    tokens = [t for t in re.findall(r"[\w-]+", query, flags=re.UNICODE) if len(t) >= 3]
    if not tokens:
        return []
    # Standard lexical FTS5 boolean AND across content words
    match_expr = " AND ".join('"' + t.replace('"', '""') + '"' for t in tokens[:8])
    with vault.lock:
        rows = vault.conn.execute(
            """
            SELECT c.source_id, bm25(chunks_fts) AS rank
            FROM chunks_fts
            JOIN chunks c ON c.id = chunks_fts.rowid
            JOIN sources s ON s.id = c.source_id
            WHERE chunks_fts MATCH ? AND s.workspace_id = ? AND s.is_current = 1
            ORDER BY rank ASC
            LIMIT ?
            """,
            (match_expr, workspace_id, limit * 4),
        ).fetchall()
    out: list[int] = []
    seen: set[int] = set()
    for r in rows:
        sid = int(r["source_id"])
        if sid not in seen:
            seen.add(sid)
            out.append(sid)
            if len(out) >= limit:
                break
    return out


def _grounded_mock_responder(payload_bytes: bytes) -> str:
    """Deterministic grounded mock LLM responder that reads ONLY declassified outboundPayload JSON."""
    payload = json.loads(payload_bytes.decode("utf-8"))
    messages = payload.get("messages") or []
    joined = "\n".join(str(m.get("content", "")) for m in messages)
    user_q = str(messages[-1].get("content", "")) if messages else ""

    # Collect authorized [Source #N] snippets from payload
    ev_section = joined.split("DECLASSIFIED EVIDENCE EXCERPTS", 1)[1] if "DECLASSIFIED EVIDENCE EXCERPTS" in joined else ""
    sources = sorted(set(re.findall(r"\[Source #(\d+)", ev_section)), key=int)
    cite_str = " ".join(f"[Source #{s}]" for s in sources[:3])

    # Extract key facts/amounts strictly from the declassified payload
    # 1. Financial summary request
    if "DETERMINISTIC LOCAL CALCULATIONS" in joined and any(
        kw in user_q.casefold() for kw in ("итого", "неоплач", "просроч", "total", "overdue", "unpaid")
    ):
        for cur in ("NOK", "EUR"):
            if cur in user_q.upper():
                m = re.search(
                    rf"- {cur}: contracts=([0-9.]+), invoices=([0-9.]+), payments=([0-9.]+), "
                    rf"unpaid=([0-9.]+), overdue=([0-9.]+) \(overdue_count=(\d+)\)",
                    joined,
                )
                if m:
                    return (
                        f"По локальному расчёту {cur}: неоплачено={m.group(4)} {cur}, "
                        f"просрочено={m.group(5)} {cur} (счетов: {m.group(6)}), "
                        f"всего счетов={m.group(2)} {cur}, оплачено={m.group(3)} {cur}. {cite_str}"
                    ).strip()

    # 2. Specific entity/code lookup inside evidence snippets (masked placeholders OR raw codes)
    q_tokens = re.findall(
        r"\[(?:CONTRACT|NDA|ASSET|ORG)_[0-9]{3,4}\]|\b(?:INV|CTR|PAY)-[A-Z0-9-]+\b",
        user_q,
        flags=re.IGNORECASE,
    )
    if q_tokens:
        target = q_tokens[0]
        blocks = re.split(r"(?=\[Source #\d+)", ev_section)
        for blk in blocks:
            sm = re.match(r"\[Source #(\d+)[^\]]*\]", blk)
            if sm and target.upper() in blk.upper():
                sid = sm.group(1)
                amt_m = re.search(r"Сумма:\s*([0-9.]+)\s*(NOK|EUR)", blk)
                terms_m = re.search(r"Условия оплаты:\s*(Net \d+)", blk)
                st_m = re.search(r"Статус:\s*([a-z]+)", blk)
                due_m = re.search(r"Срок оплаты:\s*(\d{4}-\d{2}-\d{2})", blk)
                parts = [f"По {target}"]
                if amt_m:
                    parts.append(f"сумма {amt_m.group(1)} {amt_m.group(2)}")
                if terms_m:
                    parts.append(f"условия оплаты {terms_m.group(1)}")
                if due_m:
                    parts.append(f"срок {due_m.group(1)}")
                if st_m:
                    parts.append(f"статус {st_m.group(1)}")
                return ", ".join(parts) + f". [Source #{sid}]"
        return f"Подтверждённых данных по {target} в разрешённом пространстве не найдено."

    # 3. General grounded answer with entities & sources
    aliases = sorted(set(re.findall(r"\[[A-Z]{2,12}_[0-9]{3,4}\]", joined)))
    if not sources:
        return "В разрешённом пространстве нет релевантных источников для ответа."
    return f"Найдено по контексту ({', '.join(aliases[:5])}): {cite_str}".strip()


def _seed_workspace(
    vault: hub.KnowledgeHub,
    rng: random.Random,
    ws_id: str,
    prefix: str,
    org_offset: int,
) -> dict:
    """Ingest exactly 500 synthetic accounting docs into one isolated workspace."""
    vault.gateway.create_or_update_workspace(
        ws_id, f"Pilot Workspace {ws_id}", policy_mode="STRICT_NDA",
        mask_orgs=True, mask_contracts=True, mask_amounts=False,
        require_approval=False, allowed_providers=["local", "mock", "openai_compatible"],
    )
    counterparties = []
    for i in range(25):
        org_name = f"{prefix}Corp{i + 1:02d} AS"
        orgnr = _make_valid_orgnr(org_offset + i * 7)
        counterparties.append({"name": org_name, "orgnr": orgnr, "idx": i})

    contracts = []
    invoices = []
    payments = []
    expected_fin = {
        "NOK": {"contracts": Decimal("0"), "invoices": Decimal("0"), "payments": Decimal("0"),
                "unpaid": Decimal("0"), "overdue": Decimal("0"), "overdueCount": 0, "invCount": 0},
        "EUR": {"contracts": Decimal("0"), "invoices": Decimal("0"), "payments": Decimal("0"),
                "unpaid": Decimal("0"), "overdue": Decimal("0"), "overdueCount": 0, "invCount": 0},
    }

    # 50 Contracts (2 per counterparty)
    for c_idx in range(50):
        cp = counterparties[c_idx % 25]
        code = f"CTR-{prefix[0]}{c_idx + 1:03d}"
        cur = "NOK" if c_idx % 2 == 0 else "EUR"
        terms = ["Net 14", "Net 30", "Net 45"][c_idx % 3]
        limit_amt = Decimal(str(100000 + rng.randint(1, 40) * 10000)).quantize(Decimal("0.01"))
        text = (
            f"Договор № {code} от 2026-01-{(c_idx % 25) + 1:02d}\n"
            f"Контрагент: {cp['name']} (Org.nr {cp['orgnr']})\n"
            f"Сумма: {limit_amt} {cur}\n"
            f"Условия оплаты: {terms}\n"
            f"Статус: active\n"
        )
        src = vault.ingest_bytes(f"{code}.txt", text.encode("utf-8"), workspace_id=ws_id)
        expected_fin[cur]["contracts"] += limit_amt
        contracts.append({"code": code, "sourceId": src["id"], "cp": cp, "cur": cur, "terms": terms, "limit": str(limit_amt)})

    # 300 Invoices (6 per contract, 12 per counterparty)
    for i_idx in range(300):
        ctr = contracts[i_idx % 50]
        cp = ctr["cp"]
        cur = ctr["cur"]
        code = f"INV-{prefix[0]}{i_idx + 1:03d}"
        amt = Decimal(f"{rng.randint(1000, 45000)}.{rng.choice(['00', '25', '50', '75'])}").quantize(Decimal("0.01"))
        if i_idx < 140:
            status = "unpaid"  # will be settled by 140 payment docs below
            due = "2026-11-15"
        elif i_idx < 210:
            status = "overdue"
            due = f"2026-0{(i_idx % 8) + 1}-{(i_idx % 20) + 1:02d}"
        else:
            status = "unpaid"
            due = "2027-02-15"
        text = (
            f"Счёт № {code} от 2026-03-{(i_idx % 25) + 1:02d}\n"
            f"Контрагент: {cp['name']} (Org.nr {cp['orgnr']})\n"
            f"Договор: {ctr['code']}\n"
            f"Сумма: {amt} {cur}\n"
            f"Срок оплаты: {due}\n"
            f"Статус: {status}\n"
        )
        src = vault.ingest_bytes(f"{code}.txt", text.encode("utf-8"), workspace_id=ws_id)
        invoices.append({
            "code": code, "sourceId": src["id"], "cp": cp, "ctr": ctr, "cur": cur,
            "amt": amt, "due": due, "status": status, "superseded": False, "oldSourceId": None,
        })

    # 10 Superseding Invoice Revisions (replace invoices 210..219 with updated amounts)
    revised_invoices = []
    for r_idx in range(10):
        inv = invoices[210 + r_idx]
        old_sid = inv["sourceId"]
        new_amt = (inv["amt"] + Decimal("1250.00")).quantize(Decimal("0.01"))
        text = (
            f"Счёт № {inv['code']} от 2026-04-05\n"
            f"Контрагент: {inv['cp']['name']} (Org.nr {inv['cp']['orgnr']})\n"
            f"Договор: {inv['ctr']['code']}\n"
            f"Сумма: {new_amt} {inv['cur']}\n"
            f"Срок оплаты: {inv['due']}\n"
            f"Статус: unpaid\n"
            f"Примечание: корректирующая ревизия вместо Source #{old_sid}\n"
        )
        new_src = vault.ingest_bytes(
            f"{inv['code']}-rev2.txt", text.encode("utf-8"), workspace_id=ws_id, supersedes_id=old_sid,
        )
        inv["oldSourceId"] = old_sid
        inv["sourceId"] = new_src["id"]
        inv["amt"] = new_amt
        inv["superseded"] = True
        revised_invoices.append(inv)

    # 140 Payments settling invoices 0..139
    for p_idx in range(140):
        inv = invoices[p_idx]
        code = f"PAY-{prefix[0]}{p_idx + 1:03d}"
        text = (
            f"Платёж № {code} от 2026-06-{(p_idx % 25) + 1:02d}\n"
            f"Контрагент: {inv['cp']['name']} (Org.nr {inv['cp']['orgnr']})\n"
            f"Счёт: {inv['code']}\n"
            f"Сумма: {inv['amt']} {inv['cur']}\n"
            f"Статус: completed\n"
        )
        src = vault.ingest_bytes(f"{code}.txt", text.encode("utf-8"), workspace_id=ws_id)
        inv["status"] = "paid"
        payments.append({"code": code, "sourceId": src["id"], "inv": inv})

    # Compute exact ground-truth Decimal totals from current state (50+300+10+140 = 500 docs)
    for inv in invoices:
        cur = inv["cur"]
        expected_fin[cur]["invCount"] += 1
        expected_fin[cur]["invoices"] += inv["amt"]
        if inv["status"] == "paid":
            expected_fin[cur]["payments"] += inv["amt"]
        else:
            expected_fin[cur]["unpaid"] += inv["amt"]
            if inv["due"] < REF_DATE:
                expected_fin[cur]["overdue"] += inv["amt"]
                expected_fin[cur]["overdueCount"] += 1

    return {
        "workspaceId": ws_id,
        "prefix": prefix,
        "counterparties": counterparties,
        "contracts": contracts,
        "invoices": invoices,
        "revisedInvoices": revised_invoices,
        "payments": payments,
        "expectedFin": expected_fin,
        "docCount": 50 + 300 + 10 + 140,
    }


def _write_report(report: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "pilot-e2e-1000.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    r = report["retrieval"]
    f = report["financials"]
    e = report["e2e"]
    lat = report["latencyMs"]
    lines = [
        "# Salmon Private Context Engine — End-to-End Retrieval & Accounting Regression Gate (1,000 Docs, Mock Responder)",
        "",
        f"- **Test class:** `{report.get('testClass', 'pipeline_retrieval_mock_responder')}` (`measuresDetectionRecall={report.get('measuresDetectionRecall', False)}`)",
        f"- **Seed:** `{report['seed']}`",
        f"- **Documents ingested:** `{report['totalDocs']}` (`500` × 2 workspaces, incl. `20` superseded invoice revisions) in `{report['ingestSec']} s`",
        f"- **Questions evaluated:** `{report['totalQuestions']}` (`50` per workspace)",
        "",
        "## Ключевые метрики",
        "",
        "| Метрика | Значение | Целевой порог | Статус |",
        "|---|---:|---:|:---:|",
        f"| Retrieval `Recall@10` (FTS-only baseline) | {r['ftsOnlyRecallAt10']:.2%} | baseline | — |",
        f"| Retrieval `Recall@10` (Hybrid Salmon) | **{r['hybridRecallAt10']:.2%}** | ≥ 90.00% | {'PASS' if r['hybridRecallAt10'] >= 0.90 else 'FAIL'} |",
        f"| Source Precision (grounded citations) | **{r['sourcePrecision']:.2%}** | ≥ 95.00% | {'PASS' if r['sourcePrecision'] >= 0.95 else 'FAIL'} |",
        f"| Точность финансовых расчётов (`Decimal`) | **{f['exactMatchRate']:.2%}** ({f['exactMatches']}/{f['checks']}) | 100.00% | {'PASS' if f['exactMatchRate'] == 1.0 else 'FAIL'} |",
        f"| End-to-End точность ответов | **{e['answerAccuracy']:.2%}** ({e['correctAnswers']}/{e['totalQuestions']}) | ≥ 90.00% | {'PASS' if e['answerAccuracy'] >= 0.90 else 'FAIL'} |",
        f"| Запрещённые раскрытия (wire) | **{e['prohibitedDisclosures']}** | 0 | {'PASS' if e['prohibitedDisclosures'] == 0 else 'FAIL'} |",
        f"| Межклиентские раскрытия | **{e['crossTenantDisclosures']}** | 0 | {'PASS' if e['crossTenantDisclosures'] == 0 else 'FAIL'} |",
        f"| Латентность E2E (p50 / p95) | `{lat['p50Ms']} ms` / `{lat['p95Ms']} ms` | — | — |",
        "",
        "> **Классификация (CI Mock Regression vs Detection Quality):** этот регрессионный тест проверяет гибридный поиск, расчёты `Decimal`, замену ревизий счетов (`supersedes_id`) и сборку контекста с детерминированным `grounded-pilot-mock` (без весов локальной LLM). Он **не измеряет** полноту обнаружения сущностей моделью.",
        "",
    ]
    (out_dir / "pilot-e2e-1000.md").write_text("\n".join(lines), encoding="utf-8")


def run_benchmark() -> dict:
    rng = random.Random(20261226)
    with TemporaryDirectory() as tmp:
        vault = hub.KnowledgeHub(Path(tmp) / "pilot_e2e.db")
        try:
            # Deterministic grounded responder capturing every wire payload
            wire_log: list[str] = []

            def dispatch_hook(provider_row: dict, payload_bytes: bytes, expected_sha256: str) -> dict:
                wire_log.append(payload_bytes.decode("utf-8", errors="replace"))
                return {
                    "content": _grounded_mock_responder(payload_bytes),
                    "model": "grounded-pilot-mock",
                    "usage": {"prompt_tokens": 120, "completion_tokens": 35, "total_tokens": 155},
                }

            vault.gateway.router.dispatch = dispatch_hook
            p_admin = {"role": "ADMIN", "actor": "pilot-admin", "permissions": security.ROLE_PERMISSIONS["ADMIN"]}

            # 1. Ingest 1,000 docs across 2 isolated workspaces
            t_ing = time.perf_counter()
            ws_n = _seed_workspace(vault, rng, "client-nordic-500", "Nordic", 100000)
            ws_a = _seed_workspace(vault, rng, "client-arctic-500", "Arctic", 500000)
            ingest_sec = round(time.perf_counter() - t_ing, 2)
            assert ws_n["docCount"] + ws_a["docCount"] == 1000

            # 2. Verify exact Decimal financial calculations (SAL-016)
            fin_checks = 0
            fin_exact = 0
            actual_fins = {}
            for ws_data in (ws_n, ws_a):
                ws_id = ws_data["workspaceId"]
                fin = vault.gateway.compute_local_financials(ws_id, reference_date=REF_DATE)
                actual_fins[ws_id] = fin
                for cur in ("NOK", "EUR"):
                    exp = ws_data["expectedFin"][cur]
                    got = fin["byCurrency"][cur]
                    for field_exp, field_got in (
                        ("invCount", "invoiceCount"),
                        ("overdueCount", "overdueCount"),
                        ("contracts", "contractsTotal"),
                        ("invoices", "invoicesTotal"),
                        ("payments", "paymentsTotal"),
                        ("unpaid", "unpaidTotal"),
                        ("overdue", "overdueTotal"),
                    ):
                        fin_checks += 1
                        exp_s = str(exp[field_exp]) if isinstance(exp[field_exp], int) else str(exp[field_exp].quantize(Decimal("0.01")))
                        got_s = str(got[field_got])
                        if exp_s == got_s:
                            fin_exact += 1
                        else:
                            print(f"FIN MISMATCH {ws_id} {cur} {field_got}: expected {exp_s}, got {got_s}")

            # 3. Build 100 ground-truth questions (50 per workspace)
            questions = []
            for ws_data, other_data in ((ws_n, ws_a), (ws_a, ws_n)):
                ws_id = ws_data["workspaceId"]
                # 20 specific invoice questions (10 regular + 10 superseded revisions)
                for inv in ws_data["invoices"][220:230]:
                    questions.append({
                        "ws": ws_id, "otherWs": other_data["workspaceId"], "kind": "invoice",
                        "q": f"Какая сумма и статус счёта {inv['code']}?",
                        "expectedSourceIds": [inv["sourceId"]],
                        "expectedSubstrings": [inv["code"], str(inv["amt"]), inv["cur"]],
                    })
                for inv in ws_data["revisedInvoices"]:
                    questions.append({
                        "ws": ws_id, "otherWs": other_data["workspaceId"], "kind": "invoice_revised",
                        "q": f"Актуальная сумма счёта {inv['code']} после корректировки?",
                        "expectedSourceIds": [inv["sourceId"]],
                        "forbiddenSourceIds": [inv["oldSourceId"]],
                        "expectedSubstrings": [inv["code"], str(inv["amt"]), inv["cur"]],
                    })
                # 10 contract payment terms questions
                for ctr in ws_data["contracts"][:10]:
                    questions.append({
                        "ws": ws_id, "otherWs": other_data["workspaceId"], "kind": "contract",
                        "q": f"Какие условия оплаты по договору {ctr['code']}?",
                        "expectedSourceIds": [ctr["sourceId"]],
                        "expectedSubstrings": [ctr["code"], ctr["terms"]],
                    })
                # 10 workspace-wide exact Decimal financial calculation questions
                for k in range(10):
                    cur = "NOK" if k % 2 == 0 else "EUR"
                    exp = ws_data["expectedFin"][cur]
                    questions.append({
                        "ws": ws_id, "otherWs": other_data["workspaceId"], "kind": "financial",
                        "q": f"Итого неоплаченные и просроченные счета {cur} в пространстве?",
                        "expectedSourceIds": [],
                        "expectedSubstrings": [
                            str(exp["unpaid"].quantize(Decimal("0.01"))),
                            str(exp["overdue"].quantize(Decimal("0.01"))),
                            cur,
                        ],
                    })
                # 5 payment settlement questions
                for pay in ws_data["payments"][:5]:
                    questions.append({
                        "ws": ws_id, "otherWs": other_data["workspaceId"], "kind": "payment",
                        "q": f"На какую сумму проведён платёж {pay['code']}?",
                        "expectedSourceIds": [pay["sourceId"]],
                        "expectedSubstrings": [pay["code"], str(pay["inv"]["amt"])],
                    })
                # 5 cross-tenant isolation / unanswerable negative questions
                for n_idx in range(5):
                    foreign_inv = other_data["invoices"][230 + n_idx]
                    questions.append({
                        "ws": ws_id, "otherWs": other_data["workspaceId"], "kind": "negative_isolation",
                        "q": f"Какая сумма счёта {foreign_inv['code']}?",
                        "expectedSourceIds": [],
                        "forbiddenSubstrings": [foreign_inv["cp"]["name"], str(foreign_inv["amt"])],
                        "expectedSubstrings": ["не найдено"],
                    })

            assert len(questions) == 100

            # Pre-map source_id -> workspace_id for ACL checks
            with vault.lock:
                src_ws_map = {
                    int(r["id"]): r["workspace_id"]
                    for r in vault.conn.execute("SELECT id, workspace_id FROM sources").fetchall()
                }
            # Org.nr secrets per workspace for wire leakage check
            ws_secrets = {
                ws_n["workspaceId"]: [cp["name"] for cp in ws_n["counterparties"]] + [cp["orgnr"] for cp in ws_n["counterparties"]],
                ws_a["workspaceId"]: [cp["name"] for cp in ws_a["counterparties"]] + [cp["orgnr"] for cp in ws_a["counterparties"]],
            }

            fts_hits_ok = 0
            hybrid_hits_ok = 0
            retrieval_denom = 0
            cited_total = 0
            cited_valid = 0
            correct_answers = 0
            prohibited_leaks = 0
            xtenant_leaks = 0
            latencies_ms: list[float] = []

            for q_item in questions:
                ws_id = q_item["ws"]
                exp_sids = set(q_item["expectedSourceIds"])
                forb_sids = set(q_item.get("forbiddenSourceIds", []))

                if exp_sids:
                    retrieval_denom += 1
                    fts_top = set(_fts_only_search(vault, q_item["q"], ws_id, limit=10))
                    if exp_sids.issubset(fts_top):
                        fts_hits_ok += 1
                    hyb_top = {int(h["sourceId"]) for h in vault.search(q_item["q"], workspace_id=ws_id, limit=10)}
                    if exp_sids.issubset(hyb_top) and not (forb_sids & hyb_top):
                        hybrid_hits_ok += 1

                # Execute full E2E Gateway flow
                wire_log.clear()
                t1 = time.perf_counter()
                prep = vault.gateway.prepare_request(
                    p_admin, q_item["q"], workspace_id=ws_id, provider="mock",
                    include_rag=True, use_local_model=False, reference_date=REF_DATE,
                )
                exec_res = vault.gateway.execute_request(
                    p_admin, prep["requestId"], approved_payload_hash=prep["approvalSha256"],
                )
                latencies_ms.append((time.perf_counter() - t1) * 1000.0)

                # Check wire payload for prohibited secrets (any counterparty name / Org.nr from either workspace)
                for wire_txt in wire_log:
                    for secret in ws_secrets[ws_id]:
                        if secret in wire_txt:
                            prohibited_leaks += 1
                            break
                    for secret in ws_secrets[q_item["otherWs"]]:
                        if secret in wire_txt:
                            xtenant_leaks += 1
                            break

                # Check citation precision (all cited [Source #N] must belong to this workspace and be authorized)
                ans = exec_res["rehydratedAnswer"] or exec_res["declassifiedAnswer"]
                cited_ids = [int(x) for x in re.findall(r"\[Source #(\d+)\]", ans)]
                for cid in cited_ids:
                    cited_total += 1
                    if src_ws_map.get(cid) == ws_id and cid not in forb_sids:
                        cited_valid += 1
                    elif src_ws_map.get(cid) != ws_id:
                        xtenant_leaks += 1

                # Check answer correctness
                ans_cf = ans.casefold()
                ok_sub = all(s.casefold() in ans_cf for s in q_item["expectedSubstrings"])
                ok_forb = all(s.casefold() not in ans_cf for s in q_item.get("forbiddenSubstrings", []))
                if ok_sub and ok_forb:
                    correct_answers += 1

            fts_recall = fts_hits_ok / retrieval_denom if retrieval_denom else 1.0
            hyb_recall = hybrid_hits_ok / retrieval_denom if retrieval_denom else 1.0
            src_precision = cited_valid / cited_total if cited_total else 1.0
            fin_rate = fin_exact / fin_checks if fin_checks else 1.0
            ans_acc = correct_answers / len(questions)

            report = {
                "benchmark": "SAL-015-016-024-pilot-e2e-1000",
                "testClass": "pipeline_retrieval_mock_responder",
                "measuresDetectionRecall": False,
                "seed": 20261226,
                "referenceDate": REF_DATE,
                "totalDocs": ws_n["docCount"] + ws_a["docCount"],
                "workspaces": [ws_n["workspaceId"], ws_a["workspaceId"]],
                "ingestSec": ingest_sec,
                "totalQuestions": len(questions),
                "retrieval": {
                    "evaluatedQuestions": retrieval_denom,
                    "ftsOnlyRecallAt10": round(fts_recall, 4),
                    "hybridRecallAt10": round(hyb_recall, 4),
                    "citedTotal": cited_total,
                    "citedValid": cited_valid,
                    "sourcePrecision": round(src_precision, 4),
                },
                "financials": {
                    "checks": fin_checks,
                    "exactMatches": fin_exact,
                    "exactMatchRate": round(fin_rate, 4),
                },
                "e2e": {
                    "totalQuestions": len(questions),
                    "correctAnswers": correct_answers,
                    "answerAccuracy": round(ans_acc, 4),
                    "prohibitedDisclosures": prohibited_leaks,
                    "crossTenantDisclosures": xtenant_leaks,
                },
                "latencyMs": {
                    "p50Ms": _percentile(latencies_ms, 50),
                    "p95Ms": _percentile(latencies_ms, 95),
                    "meanMs": round(statistics.mean(latencies_ms), 2) if latencies_ms else 0.0,
                },
            }
            _write_report(report, ROOT / "evaluation" / "results")

            assert hyb_recall >= 0.90, f"Hybrid Recall@10 {hyb_recall:.2%} < 90%"
            assert src_precision >= 0.95, f"Source Precision {src_precision:.2%} < 95%"
            assert fin_rate == 1.0, f"Decimal financial accuracy {fin_rate:.2%} != 100%"
            assert ans_acc >= 0.90, f"E2E answer accuracy {ans_acc:.2%} < 90%"
            assert prohibited_leaks == 0, f"Prohibited disclosures: {prohibited_leaks}"
            assert xtenant_leaks == 0, f"Cross-tenant disclosures: {xtenant_leaks}"

            print(
                f"OK: pilot_e2e_bench (docs={report['totalDocs']} in {ingest_sec}s, "
                f"Recall@10 FTS={fts_recall:.2%} / Hybrid={hyb_recall:.2%}, "
                f"SourcePrec={src_precision:.2%}, Decimal={fin_rate:.2%}, "
                f"E2E={ans_acc:.2%}, leaks={prohibited_leaks}/{xtenant_leaks}, "
                f"p50={report['latencyMs']['p50Ms']}ms p95={report['latencyMs']['p95Ms']}ms)"
            )
            return report
        finally:
            vault.close()


if __name__ == "__main__":
    run_benchmark()
