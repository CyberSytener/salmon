"""Post-hoc sensitivity to proposal order, with O0 retained."""

from acquire import *


def check():
    out = []
    for d in read(root / "cases.json")[-2:]:
        data = (root / (d["key"] + ".pdf")).read_bytes()
        with pdf.open(stream=data, filetype="pdf") as doc:
            p = doc[0]
            lines, failed, opts = server.scan_text_inputs(p, server.TEXT_CATEGORIES)
            assert not failed
            base = scan(lines, opts)
            orig = forms.gray(p)
            for order in ("original", "labels_first"):
                rank = lambda pair: int(
                    not re.search("phone|telephone|fax", pair[1][0], re.I)
                )
                l = (
                    lines
                    if order == "original"
                    else dict(sorted(lines.items(), key=rank))
                )
                boxes = rois(l)
                m = base
                stages = []
                for b in boxes:
                    extra, ev, words = crop_scan(p, b, 300)
                    m = merge(m, extra)
                    stages.append(
                        dict(
                            verify(data, m, orig, d["gold"]),
                            exact=any(d["gold"][-1][0] in s for s, _ in words.values()),
                            ocr_ms=ev[0]["ms"],
                        )
                    )
                out.append(
                    dict(order=order, style=d["key"].split("-")[-1], stages=stages)
                )
    save("roi_order.json", out)
    print(
        [
            (r["style"], r["order"], [(s["exact"], s["hits"][-1]) for s in r["stages"]])
            for r in out
        ]
    )


if __name__ == "__main__":
    check()
