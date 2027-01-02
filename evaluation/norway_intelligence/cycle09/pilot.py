"""Read one explicitly scoped synthetic pack and return a local working paper."""
import csv
import hashlib
import json
import os
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "cycle08"))
import financial

KEYS = ("entity", "account", "currency", "close", "ref")


def amount(raw):
    if not re.fullmatch(r"-?(?:\d+|\d{1,3}(?:[. \u00a0\u202f]\d{3})+),\d{2}", raw):
        raise ValueError("unresolved amount format")
    return financial.decimal(raw)


def inspect_pack(folder, baseline=False):
    if folder.is_symlink() or folder.is_junction() or folder.resolve().parent != (ROOT / "packs").resolve():
        raise ValueError("workspace")
    paths = sorted(folder.iterdir())
    if any(p.is_symlink() or p.is_junction() or not p.is_file() or p.resolve().parent != folder.resolve() for p in paths):
        raise ValueError("unexpected source")
    scope = json.loads((folder / "scope.json").read_bytes())
    if folder.name != scope["entity"]:
        raise ValueError("entity scope")
    citations = {}
    docs = []
    rows = []
    facts = []
    scans = []
    duplicates = {}
    def bound(fields):
        return all(fields.get(k) == scope[k] for k in KEYS)

    def cite(path, loc, digest):
        citations[path.name + "@" + loc] = digest

    for path in paths:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if path.name == "scope.json":
            cite(path, "workflow", digest)
        elif path.suffix == ".pdf":
            with pymupdf.open(path) as doc:
                for page in doc:
                    loc = f"p{page.number + 1}"
                    text = page.get_text()
                    if not text.strip():
                        cite(path, loc, digest)
                        text = ""
                        if os.getenv("C09_TESSDATA"):
                            try:
                                layer = page.get_textpage_ocr(full=True, dpi=180, language="nor",
                                                              tessdata=os.environ["C09_TESSDATA"])
                                text = page.get_text(textpage=layer)
                            except (RuntimeError, ValueError):
                                pass
                        scans.append(dict(file=path.name, extracted_chars=len(text)))
                    if baseline:
                        facts.extend(financial.detect(path.name, text, True))
                    pairs = [line.split(": ", 1) for line in text.splitlines() if ": " in line]
                    fields = dict(pairs)
                    if bound(fields):
                        cite(path, loc, digest)
                        if (digest, loc) not in duplicates:
                            docs.append(fields)
                            duplicates[digest, loc] = path.name
        elif path.name in ("trial.csv", "ledger.csv"):
            expected = "ledger.csv" if scope["workflow"] == "cutoff" else "trial.csv"
            with path.open(encoding="utf8", newline="") as stream:
                for idx, row in enumerate(csv.DictReader(stream, delimiter=";"), 2):
                    if baseline:
                        facts.extend(financial.detect(path.name, ";".join(row.values()), True))
                    if path.name == expected and bound(row):
                        rows.append(row)
                        cite(path, f"r{idx}", digest)
    def result(status, reason, delta=None):
        return dict(entity=scope["entity"], workflow=scope["workflow"], status=status,
                    reason=reason, delta=None if delta is None else format(delta, ".2f"),
                    currency=scope["currency"] if delta is not None else None,
                    citations=citations, scans=scans)

    if baseline:
        traces = financial.trace(facts, None)
        out = result("REVIEW_REQUIRED", "No supplied operand links")
        return dict(out, detected_tokens=len(facts), derived_claims=len(traces))
    if scans:
        return result("REVIEW_REQUIRED", "Verify raster evidence against cited original")
    if not rows:
        return result("MISSING_EVIDENCE", "No scoped ledger evidence")
    if len(rows) != 1:
        return result("AMBIGUOUS", "Multiple scoped ledger rows need allocation")
    row = rows[0]
    flow = scope["workflow"]
    close = date.fromisoformat(scope["close"])
    start = date.fromisoformat(scope["start"])
    try:
        posted = date.fromisoformat(row["posted"])
        recorded = amount(row["amount"])
        if flow != "cutoff" and posted != close:
            return result("MISSING_EVIDENCE", "No balance dated at close")
        if flow == "bank":
            values = {amount(d["saldo"]) for d in docs if "saldo" in d}
            if len(values) > 1:
                return result("AMBIGUOUS", "Conflicting closing statements")
            if not values:
                return result("MISSING_EVIDENCE", "No scoped bank balance")
            expected = values.pop()
        elif flow == "loan":
            plans = [d for d in docs if any(k.startswith("principal ") for k in d)]
            agreements = [d for d in docs if "schedule" in d and d not in plans]
            if not agreements or not plans:
                return result("MISSING_EVIDENCE", "Need linked agreement and installment schedule")
            if len(plans) != 1 or len(agreements) != 1 or plans[0]["schedule"] != agreements[0]["schedule"]:
                return result("AMBIGUOUS", "Unresolved schedule version or agreement reference")
            dues = [amount(v) for k, v in plans[0].items() if k.startswith("principal ")
                    and close < date.fromisoformat(k.split()[1]) <= date.fromisoformat(scope["next_end"])]
            if not dues:
                return result("REVIEW_REQUIRED", "Confirm schedule horizon")
            expected = sum(dues, Decimal(0))
        elif flow == "cutoff":
            invoices = [d for d in docs if "invoice_date" in d]
            if not invoices:
                return result("MISSING_EVIDENCE", "No scoped invoice")
            if len(invoices) != 1:
                return result("AMBIGUOUS", "Resolve invoice versions")
            d = invoices[0]
            issued = date.fromisoformat(d["invoice_date"])
            first, last = [date.fromisoformat(d[k]) for k in ("service_start", "service_end")]
            if first > last or first < start or first <= close < last or issued < last or posted < start:
                return result("REVIEW_REQUIRED", "Check dates and service allocation")
            expected = amount(d["total"]) if last <= close else Decimal(0)
            if posted > close:
                recorded = Decimal(0)
        else:
            raise ValueError("unsupported profile")
    except (KeyError, ValueError):
        return result("REVIEW_REQUIRED", "Check missing or unrecognized fields")
    delta = expected - recorded
    return result("DISCREPANCY" if delta else "MATCH",
                  "Potential cutoff timing difference" if delta and flow == "cutoff"
                  else "Scoped evidence minus recorded amount", delta)

