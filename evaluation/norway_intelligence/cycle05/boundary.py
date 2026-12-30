from pathlib import Path
import sys, math

here5 = Path(__file__).resolve().parent
prev4 = here5.parent / "cycle04"
sys.path.insert(0, str(prev4))
import adapter as old
from common04 import (
    root,
    save,
    read,
    digest,
    ms,
    peak,
    rev,
    gitsha,
    check_pins,
    folder,
    lab,
)

work = root / "no05-lab"
raw5 = here5 / "raw"
for p in [work, raw5]:
    p.mkdir(exist_ok=True)


def whitespace(c):
    # isspace also accepts four C0 separators outside Unicode White_Space.
    return c.isspace() and c not in "\x1c\x1d\x1e\x1f"


def normalize(doc, text, lines, pred, scan=False):
    if not isinstance(pred, list) or not text.strip():
        raise ValueError("missing output or text")
    if "\n".join(l for l, _ in lines.values()) != text:
        raise ValueError("alignment")
    # Reject missing or broken mapping even for a partially projectable span.
    for l, sp in lines.values():
        seen = set()
        for a, b, (x, y, u, v) in sp:
            if (
                type(a) != int
                or type(b) != int
                or not (0 <= a < b <= len(l) and 0 <= x < u <= 1 and 0 <= y < v <= 1)
            ):
                raise ValueError("geometry")
            seen.update(range(a, b))
        if any(j not in seen and not whitespace(ch) for j, ch in enumerate(l)):
            raise ValueError("incomplete geometry")
    valid = []
    discard = []
    for a, b, k, p in pred:
        if (
            type(a) != int
            or type(b) != int
            or not 0 <= a < b <= len(text)
            or k not in old.categories
            or type(p) not in (int, float)
            or not math.isfinite(p)
            or not 0 <= p <= 1
        ):
            raise ValueError("invalid prediction")
        value = text[a:b]
        if all(map(whitespace, value)):
            discard.append(
                dict(
                    doc=doc,
                    page=0,
                    rawSpan=[a, b],
                    tag=k,
                    confidence=p,
                    revision=rev,
                    source=gitsha,
                    reason="WHITESPACE_ONLY",
                )
            )
        else:
            valid.append([a, b, k, p])
    evidence = old.project(doc, text, lines, valid)
    if scan:
        evidence = [
            old.replace(
                e, dependency_group="ocr:tesseract:rus+eng+nor", source_id="scan"
            )
            for e in evidence
        ]
    return evidence, discard
