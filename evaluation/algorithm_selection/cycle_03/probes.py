from recovery import *
from acquire import read, root, verify, clock
from refine import refine
from sources import BASE, json


def run():
    result = []
    templates, _ = forms.load_templates(root)
    for j, d in enumerate(read(root / "cases.json")):
        if j % 3 == 0:
            continue
        data = (root / (d["key"] + ".pdf")).read_bytes()
        with pdf.open(stream=data, filetype="pdf") as doc:
            p = doc[0]
            im = forms.gray(p)
            lines, failed, opts = server.scan_text_inputs(p, server.TEXT_CATEGORIES)
            assert not failed
            base = scan(lines, opts)
            entry = {}
            key, boxes = forms.identify(im, templates)
            assert key == d["key"].split("-")[0]
            for k in range(7):
                t = clock()
                bs, refused = refine(im, templates[key][0], boxes, lines, k)
                m = merge(base, [dict(page=0, box=b) for b in bs])
                elapsed = (clock() - t) * 1000
                entry["MG" + str(k)] = dict(
                    verify(data, m, im, d["gold"]),
                    refused=refused,
                    ms=elapsed,
                    area=sum((c - a) * (d - b) for a, b, c, d in bs),
                )
            for dpi, priority, lang in [
                (240, True, "eng"),
                (300, True, "eng"),
                (300, False, "eng"),
                (300, True, "rus+eng+nor"),
            ]:
                m, ev = recover(p, lines, base, dpi, priority, lang)
                entry[f"roi_{dpi}_{int(priority)}_{lang}"] = dict(
                    verify(data, m, im, d["gold"]), events=ev
                )
            result.append(entry)
            print(j, [(k, sum(v["hits"])) for k, v in entry.items()], flush=True)
    (BASE / "probes.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    run()
