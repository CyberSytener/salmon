"""Compare module execution independently of the PDF decoder and model."""
import importlib.util
import statistics
import time
from adaptive_bench import CASES, Path, sys, json, bench
import layout_modules as current


def replay(bundle,root):
    spec = importlib.util.spec_from_file_location("reference_layouts",bundle/"app/layout_modules.py")
    old = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = old
    spec.loader.exec_module(old)
    layouts = json.loads((root/"updated.json").read_bytes())["layouts"]
    pages = []
    for source,n,_ in CASES[1:]:
        with bench.pymupdf.open(root/f"{source}-{n}.pdf") as doc:
            lines,failed = bench.server.page_lines(doc[0])
            assert not failed
            pages.append(lines)

    def batch(module):
        return [(hits,list(times),fast) for hits,times,fast in (
            module.route(lines,layouts,bench.server.TEXT_CATEGORIES,0,bench.server.LABELS)
            for lines in pages)]

    expected = batch(old)
    samples = {"reference":[],"optimized":[]}
    for i in range(16):
        order = [(old,"reference"),(current,"optimized")]
        for module,key in order[::1 if i%2 else -1]:
            start = time.perf_counter()
            results = batch(module)
            samples[key].append(1000*(time.perf_counter()-start))
            assert results == expected
    result = dict(groups=current.library_groups(layouts),pages=len(pages),milliseconds=samples,
                  median={k:statistics.median(v) for k,v in samples.items()})
    bench.save(root/"replay.json",result)
    print(result["median"])


if __name__ == "__main__":
    replay(Path(sys.argv[1]),Path(sys.argv[2]))
