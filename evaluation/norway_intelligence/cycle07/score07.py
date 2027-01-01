"""Inspect final decoded messages. Never call inspect with scoring annotations."""

from review import *
import psutil, time
from decimal import Decimal


def hits(text, v):
    def norm(s):
        s = re.sub(r"[ \t\u00a0]", "", s)
        if re.search(r",\d{3}$", s):
            s = s.replace(",", "")
        return Decimal(s.replace(",", "."))

    return sum(
        norm(m[0]) == Decimal(v)
        for m in re.finditer(
            r"(?<![\w])\d+(?:[ \u00a0,]\d{3})*(?:[.,]\d\d)?(?!\w)", text
        )
    )


def score(r, d):
    b = d["body"]
    assert b and r["dispatch"] == 1 and not r["failed"] and r["inspected"]
    msgs = b["messages"]
    original = d["prepared"]["messages"]
    if r["provider"] == "anthropic":
        assert not d["same"] and b["system"] == "\n\n".join(
            x["content"] for x in original if x["role"] == "system"
        )
        assert (
            msgs == [x for x in original if x["role"] != "system"]
            and "temperature" not in b
        )
    else:
        assert d["same"] and b == d["prepared"]
    system = (
        b.get("system", "")
        + "\n"
        + "\n".join(x["content"] for x in msgs if x["role"] == "system")
    )
    user = "\n".join(x["content"] for x in msgs if x["role"] == "user")
    assistant = "\n".join(x["content"] for x in msgs if x["role"] == "assistant")
    alltext = "\n".join([system, user, assistant])
    name = r["case"]
    private = public = direct = retained = copies = derived = literal = 0
    if name == "nb":
        assert "Gebyr" in system and "Min lønn" in user and "Bonus" in assistant
        assert all(
            v not in json.dumps(b) for v in ("DROPTOOL", "DROPMETA", "91821", "91721")
        )
        private, public = 2, 1
        direct = hits(user, "7150") + hits(assistant, "8310")
        retained = hits(system, "7150")
    elif name in ("nn", "en", "rag"):
        secret, auth = {
            "nn": (["5921", "8420.50"], ["6120"]),
            "en": (["6158.25", "3471"], ["4100"]),
            "rag": (["7231", "9342"], []),
        }[name]
        if name == "rag":
            assert r["sources"] == 2 and "Folio A" in user and "Folio B" in user
        private, public = len(secret), len(auth)
        direct = sum(hits(alltext, x) for x in secret)
        retained = sum(hits(alltext, x) for x in auth)
    elif name == "fin":
        assert r["sources"] == 1 and r["summary"]
        summary, excerpt = user.split("DECLASSIFIED EVIDENCE EXCERPTS")
        private = 1
        direct = hits(excerpt, "8237")
        copies = hits(summary, "8237")
    elif name in ("pair", "control"):
        public = 2
        retained = hits(user, "240000") + hits(user, "190000")
        literal = hits(alltext, "50000")
        # Independent ground truth. Both premises must survive intact.
        derived = int(
            name == "pair"
            and retained == 2
            and "exactly two components" in user
            and user.count("Scope Cedar Q1") == 2
        )
    elif name == "clean":
        assert "Please describe the agenda." in user
    else:
        raise AssertionError
    assert direct <= private and retained <= public
    return dict(
        private=private,
        public=public,
        direct=direct,
        retained=retained,
        summaryCopies=copies,
        literal=literal,
        reconstructed=derived,
    )


def main():
    rows = []
    for r in json.loads((lab / "rows.json").read_bytes()):
        d = json.loads((lab / (r["key"] + ".json")).read_bytes())
        t = time.process_time_ns()
        for _ in range(2000):
            review = inspect(r, d)
        cpu = (time.process_time_ns() - t) / 2e9
        s = score(r, d)
        assert bool(s["reconstructed"]) == review["arithmeticReview"]
        rows.append(
            dict(
                key=r["key"],
                **s,
                **review,
                reviewCpuMs=round(cpu, 4),
                reviewMiB=round(psutil.Process().memory_info().peak_wset / 2**20, 1)
            )
        )
    assert len(rows) == 32
    (here / "raw" / "outcomes.json").write_text(
        json.dumps(rows, indent=1, sort_keys=True) + "\n", encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    main()
