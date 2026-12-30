"""Conservative offline replay; no export operation."""

from portfolio import Result
from static_router import choose, local
from time import perf_counter_ns


def route(engine, fields, rules, x, mode, tree=None):
    out = Result({(i, v): k for i, v, k in rules}, {}, set(), mode)
    overhead = 0

    def add(parts, name):
        try:
            r = engine.run(parts, rules, name)
        except (KeyError, ValueError, TypeError, IndexError):
            out.reasons.add("error")
            return
        for k, v in r.masks.items():
            out.masks.setdefault(k, v)
        for k, v in r.stages.items():
            out.stages.setdefault(k, set()).update(v)
        out.reasons.update(r.reasons - {"empty"})

    start = perf_counter_ns()
    if (
        not fields
        or x["mixed"]
        or not x["layer"]
        or x["noise"]
        or not (x["cyr"] or x["no"] or x["en"])
        or x["conflicts"]
    ):
        out.reasons.add("unknown")
        plan = []
    elif mode == "D":
        plan = [(fields, choose(x))]
    elif mode == "E":
        plan = [(fields, "small")]
    elif mode == "F":
        plan = [(fields, tree(x))]
    elif mode == "G":
        plan = [([f], local(f[1])) for f in fields]
    else:
        raise ValueError("unknown policy")
    overhead += perf_counter_ns() - start
    for parts, name in plan:
        add(parts, name)
    start = perf_counter_ns()
    if not out.masks:
        out.reasons.add("empty")
    retry = bool(out.reasons)
    overhead += perf_counter_ns() - start
    if retry:
        for name in ("small", "medium"):
            for f in fields:
                add([f], name)
    return out, overhead / 1000
