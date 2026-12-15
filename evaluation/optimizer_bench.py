"""Compare pinned local inference configurations on identical public pages."""
from adaptive_bench import CASES, bench, Path, sys, json
from score_adaptive import TABLES, CHECKS, BILLS, scoring
import importlib.util


def run(bundle, root, mode):
    if mode.startswith("reference"):
        for name in ("layout_modules","server"):
            spec = importlib.util.spec_from_file_location(name,bundle/"app"/(name+".py"))
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
        bench.server = module
    layouts = json.loads((root/"updated.json").read_bytes())["layouts"]
    bench.TEST = CASES[1:]
    bench.train = lambda folder: layouts
    compact = mode.startswith("compact")
    if mode.endswith("stress"):
        bench.TEST = [case for case in bench.TEST if case in CASES[-8:] or case in CASES[1:2]]
        bench.train = lambda folder: []
    bench.baseline(bundle,root,mode+"fast",layers=0 if compact else 30 if mode.startswith(("reference","mixed")) else 99,
                   monitor=True,
                   weights=Path(sys.argv[4]) if compact else None,
                   digest="ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a" if compact else None)
    scoring.BILLS = BILLS
    scoring.CHECKS = {}
    for source,pages in TABLES.items():
        offset = {"13":0,"14":1000}.get(source,200000)
        for page,keys in zip(pages,CHECKS[source],strict=True):
            scoring.CHECKS[f"{source}-{page}"] = [offset+int(key) for key in keys.split()]
    bench.save(root/(mode+"-score.json"),scoring.measure(root,mode+"fast"))


if __name__=="__main__":
    run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
