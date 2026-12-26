import pathlib, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "outputs/redactor"))
import server
import os

no = Path(os.environ["SALMON_NORWAY"])
work = Path(os.environ["SALMON_WORK"])


def read(p):
    return [json.loads(l) for l in p.read_text(encoding="utf8").splitlines()]


meta = json.loads((no / "dataset.json").read_bytes())
assert not set(meta["train"]["source_hashes"].values()) & set(
    meta["holdout"]["source_hashes"].values()
)


def prep(d):
    if "entities" in d:
        lines = dict(enumerate(d["lines"], 1))
        gold = [
            [next(i for i, s in lines.items() if m["text"] in s), m["text"], m["kind"]]
            for m in d["entities"]
        ]
    else:
        lines = {int(k): s for k, s in d["lines"].items()}
        gold = [[m["line"], m["quote"], m["kind"]] for m in d["matches"]]
    inp = {
        i: (s, [(j, j + 1, (j, i, j + 1, i + 1)) for j in range(len(s))])
        for i, s in lines.items()
    }
    rules = [
        [m["box"][1], m["text"], m["kind"]] for m in server.scan_page(0, inp, False)[0]
    ]
    fields = []
    for i, s in lines.items():
        for part in re.split(r"\s+[|/]\s+", s):
            part = part.strip()
            pair = re.split(r":\s*|\s{2,}", part, maxsplit=1)
            v = pair[-1].strip()
            v = re.sub(r"^=\s+", "", v)
            if len(pair) == 2:
                part = pair[0] + ": " + v
            elif part.startswith("= "):
                part = v
            elif v.isdecimal() and " / " in s:
                part = s
            if not v:
                continue
            covered = any(n == i and v == q for n, q, k in rules)
            fields.append([i, part.strip(), v, covered])
    return dict(gold=gold, rules=rules, fields=fields)


sets = {
    "train": read(no / "train.jsonl")
    + read(work / "training-deepseek-data/train.jsonl"),
    "public": read(no / "holdout.jsonl"),
    "roles": read(no / "holdout-brreg-roles.jsonl"),
    "general": read(work / "evaluation-corpus-v1/truth.jsonl"),
}
sets["extra"] = read(work / "training-deepseek-data/validation.jsonl")
out = {k: list(map(prep, v)) for k, v in sets.items()}
for k, docs in out.items():
    print(
        k,
        len(docs),
        sum(len(d["gold"]) for d in docs),
        sum(len(d["rules"]) for d in docs),
    )
Path("parsed.json").write_text(json.dumps(out), encoding="utf8")
