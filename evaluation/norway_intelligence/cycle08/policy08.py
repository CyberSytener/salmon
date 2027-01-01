from pathlib import Path
import sys, re, subprocess
from financial import sha, detect, trace
from cases08 import cases, TRACE
from selections08 import KEEP

here = Path(__file__).resolve().parent
root = here.parents[3]
product = root / "no08-pin"
sys.path.extend([str(here.parent / "cycle06"), str(product / "outputs/redactor")])
from disclosure import Context, Order, Occurrence, validate
import hub, server

pin = "56be41b362887000ec59b48e41a472998fa1bdb2"


def check():
    assert (
        subprocess.check_output(["git", "-C", product, "rev-parse", "HEAD"])
        .decode()
        .strip()
        == pin
    )
    assert not subprocess.check_output(["git", "-C", product, "status", "--porcelain"])
    assert all(
        x["mode"] == "DISABLED" and not x["registered"]
        for x in server.saap_hooks.REGISTRY.status().values()
    )
    for path, key in [
        (
            "cases08.py",
            "6c8f54130be50e6d3d1a19505c4f4428957fbe5ee6e7fedb60312fd5ef864fe4",
        ),
        (
            "selections08.py",
            "411e337a8c04e13a634525ecfc76c9a85e4e258ed77a062967d3b2e0968d4cb3",
        ),
    ]:
        assert sha((here / path).read_text(encoding="utf8")) == key


def baseline(g, ws, text):
    repl, _, apply = g._collect_workspace_replacements(
        ws, [text], use_local_model=False
    )
    masked = apply(text, repl)
    # Recover the positions of actual substitutions, requiring lossless replay.
    inverse = {token: v for v, token in repl.items()}
    cursor = 0
    spans = []
    restore = ""
    for m in re.finditer(r"\[[A-Z_]+_\d+\]", masked):
        restore += masked[cursor : m.start()]
        raw = inverse[m[0]]
        spans.append((len(restore), len(restore) + len(raw)))
        restore += raw
        cursor = m.end()
    assert (restore + masked[cursor:]).casefold() == text.casefold()
    return tuple(spans)


def ctx(i, text):
    return Context(
        "study08",
        str(i),
        sha(text),
        sha(repr(TRACE.get(i))),
        "financial-review",
        "local",
        "preview",
        8,
        pin,
    )


def occ(text, line, a, b):
    return Occurrence(0, line, a, b, (), sha(text[a:b]))


def ledger():
    registry = {}
    for i, (j, line, value) in KEEP.items():
        text = cases()[i]
        lines = text.split("\n")
        assert lines[j] == line and line.count(value) == 1
        a = sum(len(x) + 1 for x in lines[:j]) + line.index(value)
        registry[i] = (
            Order(
                "operator",
                "USER",
                ctx(i, text),
                occ(text, j, a, a + len(value)),
                "KEEP",
            ),
        )
    return registry


def plan(i, text, arm, locks, registry):
    facts = detect(str(i), text, arm in "CD") if arm != "A" else []
    derived = trace(facts, TRACE.get(i)) if arm in "CD" else []
    slots = [occ(text, f.line, f.start, f.end) for f in facts]
    batch = registry.get(i, ()) if arm == "D" else ()
    accepted, reason = validate(batch, registry.get(i, ()), ctx(i, text), slots)
    if batch and reason:
        raise ValueError(reason)
    pending = []
    kept = []
    for f, s in zip(facts, slots):
        if any(a <= f.start and f.end <= b for a, b in locks):
            continue
        if (
            s in accepted
            and not f.uncertain
            and not any(x.target == f for x in derived)
            and not any(a < f.end and f.start < b for a, b in locks)
        ):
            kept.append(f)
        else:
            pending.append(f)
    return dict(
        facts=facts,
        derived=derived,
        locks=locks,
        pending=pending,
        kept=kept,
        release=False,
    )
