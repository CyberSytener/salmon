from arbitration import metadata
from error_overlap import *
from time import perf_counter as clock


class Controller:
    """Per-document state. Budget applies only to optional work."""

    def __init__(self, budget=1200):
        self.left = budget
        self.cache = {}
        self.count = Counter()
        self.review = False
        self.fail = False
        self.routing = 0

    def step(self, action, region, estimate, fn):
        start = clock()
        key = (action, region)
        if key in self.cache:
            self.routing += clock() - start
            return self.cache[key]
        if self.left < estimate or self.count[region] >= 3:
            self.review = True
            self.routing += clock() - start
            return None
        self.count[region] += 1
        t = clock()
        try:
            result = fn()
        except (
            KeyError,
            ValueError,
            RuntimeError,
            TypeError,
            IndexError,
            ArithmeticError,
            OSError,
        ):
            self.fail = self.review = True
            result = None
        end = clock()
        self.left -= max(estimate, (end - t) * 1000)
        self.cache[key] = result
        self.routing += t - start + clock() - end
        return result


def select(fields, e, mode, state):
    # mandatory masks are handled outside selection
    keep = []
    arb = 0
    for n, (i, s, v, c) in enumerate(fields):
        if c:
            continue
        a = state.step("small", s, 0, lambda: e.score("0.6B", s))
        start = clock()
        cascade = mode in ("C0", "C3")
        general = not cascade or a is None or policy.escalate(s, a)
        if mode == "C5" and a and policy.top(a) and max(a) >= 0.99 and not metadata(s):
            general = False
        stage = "select1.7B" if cascade and a else "1.7B"
        state.routing += clock() - start
        b = state.step("general", s, 0, lambda: e.score(stage, s)) if general else None
        t = clock()
        label = (policy.top(a) if a else 0) or (policy.top(b) if b else 0)
        if cascade and a and (not general or b):
            label = policy.decide(s, a, b)
        if mode in ("C2", "C4", "C5") and metadata(s) and not state.fail:
            label = 0
        if mode == "C5" and (
            not a
            or (general and not b)
            or max(b or a) < 0.99
            or (b and policy.top(a) != policy.top(b))
        ):
            state.review = True
            label = (policy.top(a) if a else 0) or (policy.top(b) if b else 0)
        if label:
            keep.append((n, KINDS[label]))
        arb += clock() - t
    return keep, arb


def raster():
    from acquire import (
        forms,
        root,
        pdf,
        server,
        timed,
        scan,
        merge,
        crop_scan,
        geometry,
        rois,
        verify,
    )

    templates, _ = forms.load_templates(root)
    cases = read(root / "cases.json")
    engine = Replay(ROOT, "forms")
    results = []
    for idx, d in enumerate(cases):
        if d["key"].endswith("text"):
            continue
        data = (root / (d["key"] + ".pdf")).read_bytes()
        with pdf.open(stream=data, filetype="pdf") as doc:
            p = doc[0]
            orig = forms.gray(p)
            lines, failed, opts = server.scan_text_inputs(p, server.TEXT_CATEGORIES)
            mandatory = merge(
                scan(lines, opts), [dict(page=0, box=b) for b in d["rules"]]
            )
            record = {}
            for mode in ("C0", "C1", "C2", "C3", "C4", "C5"):
                state = Controller()
                state.review = failed
                t = clock()
                keep, arb = select(d["fields"], engine, mode, state)
                m = merge(mandatory, [dict(page=0, box=d["boxes"][n]) for n, k in keep])
                if mode in ("C3", "C4", "C5"):
                    start = clock()
                    boxes = rois(lines)
                    state.routing += clock() - start
                    for b in boxes:
                        extra = state.step(
                            "roi300", b, 100, lambda: crop_scan(p, b, 300)
                        )
                        if extra:
                            m = merge(m, extra[0])
                    if mode == "C5" and (state.review or not boxes):
                        g = state.step(
                            "spatial", "page", 670, lambda: geometry(orig, templates)
                        )
                        if not g or g[1]:
                            state.review = True
                        else:
                            m = merge(m, g[0])
                if not m:
                    state.review = True
                assert {tuple(x["box"]) for x in mandatory} <= {
                    tuple(x["box"]) for x in m
                }
                elapsed = (clock() - t) * 1000
                z = verify(data, m, orig, d["gold"])
                record[mode] = dict(
                    z,
                    review=state.review,
                    failed=state.fail,
                    route_ms=state.routing * 1000,
                    arb_ms=arb * 1000,
                    stage_ms=elapsed,
                    steps=dict(Counter(k[0] for k in state.cache)),
                )
            results.append(dict(id=oid("irs", idx), runs=record))
            save("raster_controller.json", results)
            print(idx, [sum(v["hits"]) for v in record.values()], flush=True)


if __name__ == "__main__":
    raster()
