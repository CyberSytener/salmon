"""Paired CPU evaluation. No document data written to the research tree."""

from threats import *
from metrics import raster
from score import np, pdf
from run import s, policy


def render(path, sets):
    with pdf.open(path) as src:
        ink = np.asarray(s.page_image(src[0], 2400).convert("L")) < 150
    dest = work6 / "audit.out"
    cache = {}
    for boxes in sets:
        key = tuple(sorted(boxes))
        if key not in cache:
            items = [dict(page=0, kind="other", box=list(b)) for b in key]
            out = s.export_pdf(path.read_bytes(), items)
            s.pdf_verify.verify_exported_pdf(out, 1, s.masks_by_page(items, 1))
            dest.write_bytes(out)
            cache[key] = raster(dest, ink, boxes)
        yield cache[key]


def original(doc, lines, d):
    base = base_hits(doc, lines, False)
    text = "\n".join(l for l, sp in lines.values())
    ev, _ = normalize(doc, text, lines, d["pred"])
    masks, q, _ = policy(doc, lines, base, ev, False)
    return dict(
        masks=masks,
        pending=set().union(*q),
        fixed={x.bounding_box for x in base if x.mandatory or not x.review_only},
        decisions=[],
        release=False,
        failed="",
        rejected="",
    )


def compare():
    rows = []
    for j, (doc, path, lines) in enumerate(inputs()):
        d = read(work6 / (doc + ".pred"))
        ctx, batch = bind_ledger(doc, path, lines)
        slots = fields(lines)
        groups = display_groups(slots, DISPLAY.get(doc, ()))
        arms = {}
        attack, bad = list(attacks(batch))[[0, 2, 5, 8, 15, 16][j]]
        for arm, orders in [
            ("c05", None),
            ("valid", batch),
            ("missing", ()),
            ("invalid", bad),
        ]:
            t = ms()
            r = (
                original(doc, lines, d)
                if orders is None
                else process(doc, path, lines, d, orders, SCOPE)
            )
            elapsed = ms() - t
            assert not r["failed"] and not r["release"]
            if arm == "invalid":
                assert r["rejected"] and not kept(r)
            if orders is not None:
                assert (
                    r["original"] == arms["c05"]["masks"]
                    and r["original_pending"] == arms["c05"]["pending"]
                )
            r.update(dt=round(elapsed, 3), peak=peak())
            arms[arm] = r
        key = work6 / "score.key"
        assert (
            digest(key)
            == "adba011ec0f9a429d08c1c1dc58aaee87cf9c0a6f978ec413917a398af02d141"
        )
        labels = read(key)[doc]
        assert len(labels) == len(slots)
        checks = render(
            path,
            [b for r in arms.values() for b in [r["masks"], r["masks"] | r["pending"]]],
        )
        for arm, r in arms.items():
            preview, confirm = next(checks), next(checks)
            unresolved = {
                x.row for x in slots if any(overlap(x.box, b) > 0 for b in r["pending"])
            }
            extra = sum(
                not any(overlap(x.box, b) > 0 for x in slots) for b in r["pending"]
            )
            m = Counter(
                fixed=len(r["fixed"]),
                fullLocks=sum(preview(b) == confirm(b) == "full" for b in r["fixed"]),
                groups=len(groups),
                ambiguous=sum(len(g) > 1 for g in groups),
                pendingGroups=sum(bool(unresolved.intersection(g)) for g in groups),
                pending=len(unresolved) + extra,
                extra=extra,
                keep=len(kept(r)),
                conflicts=sum(bool(x["conflict"]) for x in r["decisions"]),
                submitted=len(batch) if arm == "valid" else 0,
                failures=0,
            )
            assert m["fullLocks"] == m["fixed"]
            if arm == "c05":
                baseline = [confirm(x.box) for x in slots]
                prior = {
                    x.row for x in slots if any(contained(x.box, b) for b in r["masks"])
                }
            for x, k in zip(slots, labels):
                a, b = preview(x.box), confirm(x.box)
                m["changedCompletion"] += int(b != baseline[x.row])
                m["reversedSuggestedMask"] += int(x.row in prior and x.row in kept(r))
                if k == "x":
                    m["private"] += 1
                    m["previewFull"] += a == "full"
                    m["reviewCovered"] += (
                        a != "full" and x.row in unresolved and b == "full"
                    )
                    m["confirmFull"] += b == "full"
                    m["privateExempt"] += x.row in kept(r)
                else:
                    m["public"] += 1
                    m["previewOpen"] += a == "open"
                    m["retained"] += b == "open"
                    m["retained_" + k] += b == "open"
                    m["authorizedOpen"] += b == "open" and x.row in kept(r)
                    m["total_" + k] += 1
            if arm != "c05":
                assert (
                    m["previewFull"] + m["reviewCovered"]
                    == m["confirmFull"]
                    == m["private"]
                    and not m["privateExempt"]
                )
                assert m["retained"] == m["authorizedOpen"] == m["keep"]
            rows.append(
                dict(
                    doc=doc,
                    arm=arm,
                    attack=attack if arm == "invalid" else "",
                    reject=r["rejected"],
                    cpuMs=r["dt"],
                    modelMs=d["dt"],
                    modelPeak=d["ram"],
                    workerPeak=r["peak"],
                    metrics=m,
                )
            )
    save(raw / "paired.json", rows)
    for arm in arms:
        subset = [x for x in rows if x["arm"] == arm]
        print(arm, sum((x["metrics"] for x in subset), Counter()))
        print(
            [
                round(float(x), 2)
                for k in ["modelMs", "cpuMs"]
                for x in np.percentile([v[k] for v in subset], [50, 95])
            ],
            max(v["modelPeak"] for v in subset),
            max(v["workerPeak"] for v in subset),
        )


if __name__ == "__main__":
    compare()
