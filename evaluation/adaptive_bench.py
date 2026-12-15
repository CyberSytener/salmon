"""Replay the same public PDFs against the previous and current packaged scanner."""
from pathlib import Path
import sys
import json
import public_forms_bench as bench

TABLES = {"0":[45,46,47,48],"1":[121,122],"2":[26,27],"3":[35,36,37],"4":[77,78],"11":[93,94,95,96],"12":[22,23,24,25,26,27,28,29,30],"13":[45,61,67,75],"14":[122,123,124,125],"15":[10],"16":[21,22,24,25,27,28]}
BILLS = {"1":[153,154],"2":[60,61],"13":[55,65],"15":[11]}
CONTRACTS = {"8":[68]}
CASES = [(int(source),n,n) for group in (TABLES,BILLS,CONTRACTS)
         for source,pages in group.items() for n in pages]


def run(bundle, root, mode):
    pack = json.loads((root/("templates.json" if mode=="previous" else mode+".json")).read_bytes())
    if mode == "previous":
        import importlib.util
        modules = {}
        for name in ("layout_modules","server"):
            spec = importlib.util.spec_from_file_location(name,bundle/"app"/(name+".py"))
            modules[name] = importlib.util.module_from_spec(spec)
            sys.modules[name] = modules[name]
            spec.loader.exec_module(modules[name])
        bench.server = modules["server"]
    elif mode not in ("adaptive","updated"):
        raise ValueError(mode)
    bench.TEST = CASES[1:] if mode=="updated" else CASES
    bench.train = lambda folder: pack["layouts"]
    bench.baseline(bundle,root,mode+"fast")


if __name__=="__main__":
    run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
