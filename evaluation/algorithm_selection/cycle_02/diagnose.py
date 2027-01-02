from acquire import *


def summarize():
    rows = read(HERE / "passes.json")
    assert len(rows) == 8
    out = {}
    for k in rows[0]["runs"]:
        rr = [r["runs"][k] for r in rows]
        pairs = [(r["runs"]["O0"], r["runs"][k]) for r in rows]
        out[k] = dict(
            fn=sum(len(v["hits"]) - sum(v["hits"]) for v in rr),
            extra=sum(v["extra"] for v in rr),
            lost=sum(v["lost"] for v in rr),
            control=sum(v["control"] for v in rr),
            fail=sum(v["failed"] for v in rr),
            recovered=sum(
                not a and b for x, y in pairs for a, b in zip(x["hits"], y["hits"])
            ),
            new=sum(
                a and not b for x, y in pairs for a, b in zip(x["hits"], y["hits"])
            ),
            step_ms=np.percentile([v["step_ms"] for v in rr], [50, 95]).tolist(),
            unique=sum(
                hit
                and not any(v["hits"][i] for name, v in r["runs"].items() if name != k)
                for r in rows
                for i, hit in enumerate(r["runs"][k]["hits"])
            ),
        )
    phone = []
    for r, d in zip(rows[-2:], read(root / "cases.json")[-2:]):
        value, rect = d["gold"][-1]
        with pdf.open(root / (d["key"] + ".pdf")) as doc:
            p = doc[0]
            lines, failed = server.page_lines(p)
            assert not failed
            area = pdf.Rect(rect)
            ink = int(
                (
                    forms.gray(p)[
                        round(rect[1] * 2.5) : round(rect[3] * 2.5),
                        round(rect[0] * 2.5) : round(rect[2] * 2.5),
                    ]
                    < 150
                ).sum()
            )
            intersect = [
                s[a:b]
                for s, spans in lines.values()
                for a, b, box in spans
                if (pdf.Rect(box) * pdf.Matrix(p.rect.width, p.rect.height)).intersects(
                    area
                )
            ]
            phone.append(
                dict(
                    id=r["id"],
                    ink=ink,
                    words=len(intersect),
                    digits=sum(c.isdigit() for s in intersect for c in s),
                    exact={
                        k: v["exact"][-1]
                        for k, v in r["runs"].items()
                        if k not in ("O8", "O9")
                    },
                    coverage={k: v["hits"][-1] for k, v in r["runs"].items()},
                    cause=(
                        "OCR"
                        if not any(value in s for s, _ in lines.values())
                        else "UNKNOWN"
                    ),
                )
            )
    save("ocr.json", dict(scores=out, phones=phone))
    print(out, phone)


if __name__ == "__main__":
    summarize()
