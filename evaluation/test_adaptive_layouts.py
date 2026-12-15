"""Run scheduling checks on a real invoice with intersecting templates."""
from adaptive_bench import bench, Path, sys, json
import layout_modules as lm


def check(root):
    bill = json.loads((root/"templates.json").read_bytes())["layouts"][0]
    first,second = json.loads((root/"adaptive.json").read_bytes())["layouts"][:2]
    with bench.pymupdf.open(root/"1-153.pdf") as doc:
        lines,failed = bench.server.page_lines(doc[0])
        assert not failed
    def scan(layouts,stats):
        return lm.route(lines,layouts,bench.server.TEXT_CATEGORIES,0,bench.server.LABELS,stats)
    masks,times,fast = scan([first,second],{})
    assert fast and len(masks)==2 and len(times)==2
    slow = {first["id"]:dict(ms=5),second["id"]:dict(ms=4),bill["id"]:dict(ms=.1)}
    masks,times,fast = scan([first,second,bill],slow)
    assert fast and len(masks)==2 and list(times)==[bill["id"]]
    rejected = {bill["id"]:dict(good=0,bad=4,ms=.01)}
    masks,times,fast = scan([bill,first,second],rejected)
    assert len(masks)==2 and not fast and bill["id"] not in times
    conflicting = dict(first,id="000000000000",rules=[dict(first["rules"][0],kind="name")])
    masks,times,fast = scan([first,conflicting],{})
    assert not masks and not fast
    # Different template variants share the plan, but still require their own evidence.
    anchors = [lm.token(str(i)) for i in range(11)]
    left = dict(first,anchors=anchors[:10])
    right = dict(second,anchors=anchors[1:])
    group, = lm.library_groups([left,right])
    assert set(group)=={first["id"],second["id"]}
    right["enabled"] = False
    assert lm.library_groups([left,right])==[[first["id"]]]
    right["enabled"] = True
    right["anchors"] = anchors[3:]
    assert len(lm.library_groups([left,right]))==2
    assert scan([dict(first,enabled=False)],{})==([],{},False)
    print("OK: complementary fields, cost, feedback, ambiguity")


if __name__=="__main__":
    check(Path(sys.argv[1]))
