"""Norwegian Public Data Foundry Connector: Brønnøysundregistrene (Enheter, Roller, Regnskap) + TED/Doffin Tenders."""

import argparse
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import hub
import org_memory
import media


BRREG_ENHETER_URL = "https://data.brreg.no/enhetsregisteret/api/enheter"
BRREG_REGNSKAP_URL = "https://data.brreg.no/regnskapsregisteret/regnskap"
TED_SEARCH_URL = "https://api.ted.europa.eu/v3/notices/search"
DOFFIN_SEARCH_URL = "https://api.doffin.no/public/v2/search"
USER_AGENT = "Salmon-Foundry-NorwayOpenData/1.0 (+https://github.com/CyberSytener/salmon)"


def _http_json(url: str, *, method: str = "GET", payload: dict | None = None,
               headers: dict | None = None, timeout: int = 20):
    hdrs = {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
        **(headers or {}),
    }
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = Request(url, data=data, headers=hdrs, method=method)
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_brreg_entities(*, query: str = "", orgnr: str = "", municipality: str = "",
                         nace: str = "", limit: int = 15) -> list[dict]:
    """Fetch official Norwegian legal entities from Brønnøysundregistrene Enhetsregisteret (NLOD open data)."""
    if orgnr:
        clean_org = "".join(ch for ch in str(orgnr) if ch.isdigit())
        if len(clean_org) != 9:
            raise ValueError("Норвежский Org.nr должен содержать ровно 9 цифр.")
        return [_http_json(f"{BRREG_ENHETER_URL}/{clean_org}")]

    params = {"size": max(1, min(100, int(limit)))}
    if query:
        params["navn"] = query.strip()
    if municipality:
        params["forretningsadresse.kommune"] = municipality.strip().upper()
    if nace:
        params["naeringskode"] = nace.strip()
    data = _http_json(f"{BRREG_ENHETER_URL}?{urlencode(params)}")
    return data.get("_embedded", {}).get("enheter", [])


def fetch_brreg_roles(orgnr: str) -> dict | None:
    """Fetch public board members, CEO (daglig leder), and auditor roles for a Norwegian company."""
    try:
        return _http_json(f"{BRREG_ENHETER_URL}/{orgnr}/roller")
    except (HTTPError, URLError, OSError, ValueError):
        return None


def fetch_brreg_accounts(orgnr: str) -> list[dict]:
    """Fetch public annual financial statements (årsregnskap) from Brønnøysundregistrene Regnskapsregisteret."""
    try:
        data = _http_json(f"{BRREG_REGNSKAP_URL}/{orgnr}")
        return data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
    except (HTTPError, URLError, OSError, ValueError):
        return []


def fetch_ted_norway_tenders(*, query_text: str = "", notice_type: str = "competition",
                             since_date: str = "20250101", limit: int = 15) -> list[dict]:
    """Fetch recent public Norwegian procurement tenders or contract awards from TED EU/EEA Open API v3 (no API key)."""
    q = f"buyer-country IN (NOR) AND form-type={notice_type}"
    if since_date:
        q += f" AND publication-date>={since_date}"
    if query_text.strip():
        safe_q = query_text.replace('"', "").strip()
        q += f' AND notice-title ~ "{safe_q}"'
    payload = {
        "query": q,
        "fields": [
            "publication-number",
            "notice-title",
            "buyer-name",
            "buyer-country",
            "publication-date",
            "deadline-receipt-tender-date-lot",
            "classification-cpv",
            "estimated-value-proc",
            "estimated-value-cur-proc",
            "winner-name",
            "result-value-notice",
            "result-value-cur-notice",
        ],
        "limit": max(1, min(50, int(limit))),
        "page": 1,
        "scope": "ALL",
        "paginationMode": "PAGE_NUMBER",
    }
    try:
        data = _http_json(TED_SEARCH_URL, method="POST", payload=payload, timeout=25)
        return data.get("notices", [])
    except (HTTPError, URLError, OSError, ValueError):
        return []


def fetch_doffin_tenders(*, api_key: str, query_text: str = "", notice_type: str = "RESULT",
                         limit: int = 15) -> list[dict]:
    """Optional sub-threshold Norwegian public tenders from Doffin Public API v2 (requires Ocp-Apim-Subscription-Key)."""
    if not api_key:
        return []
    params = {"numHitsPerPage": max(1, min(50, int(limit))), "page": 1}
    if notice_type:
        params["type"] = notice_type
    if query_text.strip():
        params["searchString"] = query_text.strip()
    try:
        data = _http_json(
            f"{DOFFIN_SEARCH_URL}?{urlencode(params)}",
            headers={"Ocp-Apim-Subscription-Key": api_key.strip()},
            timeout=25,
        )
        return data.get("hits", []) if isinstance(data, dict) else []
    except (HTTPError, URLError, OSError, ValueError):
        return []


def _pick_localized(val) -> str:
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, list):
        return ", ".join(_pick_localized(x) for x in val if x)
    if isinstance(val, dict):
        for lang in ("nob", "nor", "nno", "eng"):
            if lang in val and val[lang]:
                return _pick_localized(val[lang])
        for v in val.values():
            if v:
                return _pick_localized(v)
    return ""


def period_end(account):
    return (account.get("regnskapsperiode") or {}).get("tilDato") or ""


def format_company_dossier_md(entity: dict, roles: dict | None, accounts: list[dict]) -> str:
    """Render a Norwegian company's public registry, roles, and annual accounts into a clean Foundry document."""
    orgnr = entity.get("organisasjonsnummer", "")
    name = entity.get("navn", f"Org {orgnr}")
    orgform = (entity.get("organisasjonsform") or entity.get("orgform") or {}).get("beskrivelse", "")
    nace = entity.get("naeringskode1") or {}
    addr = entity.get("forretningsadresse") or entity.get("postadresse") or {}
    addr_lines = [*(addr.get("adresse") or []), f"{addr.get('postnummer', '')} {addr.get('poststed', '')}".strip()]
    addr_str = ", ".join(x for x in addr_lines if x)

    lines = [
        f"# Foretaksprofil: {name}",
        f"Organisasjonsnummer: {orgnr}",
        f"Org.nr: {orgnr}",
        f"Organisasjonsform: {orgform}" if orgform else "",
        f"Næringskode: {nace.get('kode', '')} {nace.get('beskrivelse', '')}".strip() if nace else "",
        f"Forretningsadresse: {addr_str}" if addr_str else "",
        f"Kommune: {addr.get('kommune', '')}" if addr.get("kommune") else "",
        f"Antall ansatte: {entity.get('antallAnsatte')}" if entity.get("antallAnsatte") is not None else "",
        f"Stiftelsesdato: {entity.get('stiftelsesdato')}" if entity.get("stiftelsesdato") else "",
        f"Registreringsdato: {entity.get('registreringsdatoEnhetsregisteret')}" if entity.get("registreringsdatoEnhetsregisteret") else "",
        f"Konkurs: {'JA' if entity.get('konkurs') else 'NEI'}",
        f"Under avvikling: {'JA' if entity.get('underAvvikling') else 'NEI'}",
    ]
    if entity.get("konkurs") or entity.get("underAvvikling") or entity.get("underTvangsavviklingEllerTvangsopplosning"):
        lines.append("Status: critical failure — konkurs eller tvangsavvikling registrert i Brønnøysundregistrene")

    if roles and roles.get("rollegrupper"):
        lines.append("")
        lines.append("## Roller og ledelse (Brønnøysundregistrene)")
        for group in roles.get("rollegrupper", []):
            g_desc = (group.get("type") or {}).get("beskrivelse", "Rolle")
            for r in group.get("roller", []):
                if r.get("fratraadt"):
                    continue
                r_desc = (r.get("type") or {}).get("beskrivelse", g_desc)
                person = r.get("person")
                org = r.get("enhet")
                if person and person.get("navn"):
                    nv = person["navn"]
                    full_name = " ".join(x for x in (nv.get("fornavn"), nv.get("mellomnavn"), nv.get("etternavn")) if x)
                    dob = person.get("fodselsdato", "")
                    lines.append(f"{r_desc}: {full_name}" + (f" (født {dob})" if dob else ""))
                elif org:
                    oname = " ".join(org.get("navn") or [])
                    oorg = org.get("organisasjonsnummer", "")
                    lines.append(f"{r_desc}: {oname} (Org.nr: {oorg})")

    if accounts:
        lines.append("")
        lines.append("## Offentlig årsregnskap (Regnskapsregisteret)")
        for acc in sorted(accounts, key=period_end, reverse=True)[:3]:
            period = acc.get("regnskapsperiode") or {}
            p_from = period.get("fraDato", "")
            p_to = period.get("tilDato", "")
            valuta = acc.get("valuta", "NOK")
            res = acc.get("resultatregnskapResultat") or {}
            drift = res.get("driftsresultat") or {}
            innt = (drift.get("driftsinntekter") or {}).get("sumDriftsinntekter")
            driftsres = drift.get("driftsresultat")
            arsres = res.get("aarsresultat")
            ek_gjeld = acc.get("egenkapitalGjeld") or {}
            ek = (ek_gjeld.get("egenkapital") or {}).get("sumEgenkapital")
            gjeld = (ek_gjeld.get("gjeldOversikt") or {}).get("sumGjeld")
            lines.append(f"Regnskapsperiode: {p_from} – {p_to} ({valuta})")
            if innt is not None:
                lines.append(f"Driftsinntekter ({p_to[:4]}): {innt} {valuta}")
            if driftsres is not None:
                lines.append(f"Driftsresultat ({p_to[:4]}): {driftsres} {valuta}")
            if arsres is not None:
                lines.append(f"Årsresultat ({p_to[:4]}): {arsres} {valuta}")
            if ek is not None:
                lines.append(f"Sum egenkapital ({p_to[:4]}): {ek} {valuta}")
            if gjeld is not None:
                lines.append(f"Sum gjeld ({p_to[:4]}): {gjeld} {valuta}")
            if isinstance(ek, (int, float)) and ek < 0:
                lines.append(f"Risikovarsel: Negativ egenkapital ({ek} {valuta}) i årsregnskap {p_to[:4]}")

    return "\n".join(ln for ln in lines if ln != "") + "\n"


def party_lines(notice, role, label):
    names = notice.get(role + "-name")
    if isinstance(names, dict):
        names = next((names[k] for k in ("nob", "nor", "nno", "eng") if names.get(k)),
                     next(iter(names.values()), None))
    entries = names if isinstance(names, list) else [names]
    lines = []
    for entry in entries:
        name = _pick_localized(entry)
        if not name:
            continue
        # Only attach an explicit identifier when there is no ambiguity over the party.
        number = _pick_localized(notice.get(role + "-identifier"))
        if len(entries) == 1 and len(number) == 9 and number.isdecimal():
            name += f" (Org.nr: {number})"
        lines.append(f"{label}: {name}")
    return lines


def format_ted_notice_md(notice: dict, notice_type: str) -> str:
    """Render a Norwegian TED public procurement notice into a Foundry contract/tender document."""
    pub_no = str(notice.get("publication-number") or "TED-NO")
    title = _pick_localized(notice.get("notice-title")) or f"Offentlig anskaffelse {pub_no}"
    buyers = party_lines(notice, "buyer", "Oppdragsgiver")
    winners = party_lines(notice, "winner", "Leverandør (vinner)")
    pub_date = str(notice.get("publication-date") or "")[:10]
    deadline = _pick_localized(notice.get("deadline-receipt-tender-date-lot"))[:10]
    cpv = _pick_localized(notice.get("classification-cpv"))
    est_val = notice.get("estimated-value-proc") or notice.get("result-value-notice")
    if isinstance(est_val, list):
        est_val = est_val[0] if est_val else None
    cur = _pick_localized(notice.get("estimated-value-cur-proc") or notice.get("result-value-cur-notice")) or "NOK"

    lines = [
        f"# Offentlig anbud / kontrakt: {title}",
        f"Avtale nr. TED-{pub_no}",
        f"Type: {notice_type.upper()} (Norge / EØS)",
        *buyers,
        f"Publiseringsdato: {pub_date}" if pub_date else "",
        f"Tilbudsfrist: {deadline}" if deadline else "",
        f"CPV-kode: {cpv}" if cpv else "",
        *winners,
        f"Total: {est_val} {cur}" if est_val is not None else "",
        f"Kilde-URL: https://ted.europa.eu/en/notice/-/detail/{pub_no}",
    ]
    return "\n".join(ln for ln in lines if ln) + "\n"


def ingest_norway_open_data(
    vault: hub.KnowledgeHub,
    *,
    company_query: str = "",
    orgnrs: list[str] | None = None,
    municipality: str = "",
    nace: str = "",
    company_limit: int = 8,
    tender_query: str = "",
    tender_limit: int = 8,
    include_awards: bool = True,
    doffin_api_key: str = "",
    archive_dir: Path | None = None,
    use_model: bool = False,
) -> dict:
    """Fetch live Norwegian public registry, financial statements, roles, and public tenders into Salmon Foundry."""
    t0 = time.perf_counter()
    if archive_dir is not None:
        archive_dir.mkdir(parents=True, exist_ok=True)

    entities = []
    if orgnrs:
        for oid in orgnrs:
            try:
                entities.extend(fetch_brreg_entities(orgnr=oid))
            except (HTTPError, URLError, OSError, ValueError):
                continue
    elif company_query or municipality or nace or company_limit > 0:
        entities = fetch_brreg_entities(
            query=company_query, municipality=municipality, nace=nace, limit=company_limit
        )

    ingested_companies = []
    memory = org_memory.Memory(vault)
    accounts_loaded = 0
    roles_loaded = 0
    negative_equity_companies = []

    for ent in entities:
        orgnr = ent.get("organisasjonsnummer")
        if not orgnr:
            continue
        roles = fetch_brreg_roles(orgnr)
        if roles:
            roles_loaded += 1
        accounts = fetch_brreg_accounts(orgnr)
        if accounts:
            accounts_loaded += 1
            latest = max(accounts, key=period_end)
            ek = ((latest.get("egenkapitalGjeld") or {}).get("egenkapital") or {}).get("sumEgenkapital")
            if isinstance(ek, (int, float)) and ek < 0:
                negative_equity_companies.append({"orgnr": orgnr, "name": ent.get("navn", ""),
                                                  "equity": ek, "periodEnd": period_end(latest)})

        md_text = format_company_dossier_md(ent, roles, accounts)
        fname = f"brreg-{orgnr}.md"
        if archive_dir is not None:
            (archive_dir / fname).write_text(md_text, encoding="utf-8")
            (archive_dir / f"brreg-{orgnr}.raw.json").write_text(
                json.dumps({"entity": ent, "roles": roles, "accounts": accounts}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        src = vault.ingest_bytes(
            fname,
            md_text.encode("utf-8"),
            uri=f"https://data.brreg.no/enhetsregisteret/api/enheter/{orgnr}",
            use_model=use_model,
        )
        changes = memory.save(org_memory.brreg(ent))
        ingested_companies.append({
            "historyAdded": changes,
            "orgnr": orgnr,
            "name": ent.get("navn", ""),
            "sourceId": src["id"],
            "hasRoles": bool(roles),
            "accountsCount": len(accounts),
        })

    ingested_tenders = []
    if tender_limit > 0:
        ted_batches = [("competition", fetch_ted_norway_tenders(query_text=tender_query, notice_type="competition", limit=tender_limit))]
        if include_awards:
            ted_batches.append(("result", fetch_ted_norway_tenders(query_text=tender_query, notice_type="result", limit=max(1, tender_limit // 2))))
        seen_pub = set()
        for ntype, notices in ted_batches:
            for notice in notices:
                pub_no = str(notice.get("publication-number") or "")
                if not pub_no or pub_no in seen_pub:
                    continue
                seen_pub.add(pub_no)
                md_text = format_ted_notice_md(notice, ntype)
                fname = f"ted-nor-{pub_no}.md"
                if archive_dir is not None:
                    (archive_dir / fname).write_text(md_text, encoding="utf-8")
                src = vault.ingest_bytes(
                    fname,
                    md_text.encode("utf-8"),
                    uri=f"https://ted.europa.eu/en/notice/-/detail/{pub_no}",
                    use_model=use_model,
                )
                ingested_tenders.append({
                    "publicationNumber": pub_no,
                    "type": ntype,
                    "title": _pick_localized(notice.get("notice-title"))[:120],
                    "sourceId": src["id"],
                })

        if doffin_api_key:
            for hit in fetch_doffin_tenders(api_key=doffin_api_key, query_text=tender_query, limit=tender_limit):
                did = str(hit.get("id") or hit.get("doffinId") or int(time.time() * 1000))
                raw_bytes = json.dumps(hit, ensure_ascii=False, indent=2).encode("utf-8")
                fname = f"doffin-{did}.json"
                if archive_dir is not None:
                    (archive_dir / fname).write_bytes(raw_bytes)
                src = vault.ingest_bytes(fname, raw_bytes, uri=f"https://doffin.no/notices/{did}", use_model=use_model)
                ingested_tenders.append({"publicationNumber": did, "type": "doffin", "sourceId": src["id"]})

    summary = {
        "companiesIngested": len(ingested_companies),
        "rolesLoaded": roles_loaded,
        "accountsLoaded": accounts_loaded,
        "tendersIngested": len(ingested_tenders),
        "negativeEquityDetected": negative_equity_companies,
        "archiveDir": str(archive_dir) if archive_dir else None,
        "durationSeconds": round(time.perf_counter() - t0, 2),
        "companies": ingested_companies,
        "tenders": ingested_tenders,
    }
    vault.foundry.log_audit(
        "NORWAY_OPEN_DATA_SYNC",
        f"brreg:{len(ingested_companies)},ted:{len(ingested_tenders)}",
        details={"query": company_query, "municipality": municipality, "nace": nace},
    )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=hub.DEFAULT_DB)
    parser.add_argument("--archive-dir", type=Path, default=media.WORK / "norway-open-data")
    parser.add_argument("--query", default="", help="Company name search in Brønnøysundregistrene")
    parser.add_argument("--orgnr", action="append", help="Specific 9-digit Norwegian Org.nr (repeatable)")
    parser.add_argument("--municipality", default="", help="Norwegian municipality (e.g. OSLO, BERGEN, TROMSØ)")
    parser.add_argument("--nace", default="", help="NACE industry code (e.g. 03.211 for marine aquaculture)")
    parser.add_argument("--company-limit", type=int, default=12)
    parser.add_argument("--tender-query", default="", help="Optional keyword filter for TED Norway tenders")
    parser.add_argument("--tender-limit", type=int, default=10)
    parser.add_argument("--doffin-key", default=os.environ.get("DOFFIN_API_KEY", ""))
    parser.add_argument("--use-model", action="store_true")
    args = parser.parse_args()

    vault = hub.KnowledgeHub(args.db)
    try:
        result = ingest_norway_open_data(
            vault,
            company_query=args.query,
            orgnrs=args.orgnr,
            municipality=args.municipality,
            nace=args.nace,
            company_limit=args.company_limit,
            tender_query=args.tender_query,
            tender_limit=args.tender_limit,
            doffin_api_key=args.doffin_key,
            archive_dir=args.archive_dir,
            use_model=args.use_model,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        vault.close()


if __name__ == "__main__":
    main()
