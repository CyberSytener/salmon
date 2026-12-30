"""Local replay only. No editor or network calls."""

from pathlib import Path
import sys, json, math
from dataclasses import dataclass

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "small-qwen"))
import policy

KINDS = "public name contact address identifier financial secret".split()
ROUTES = ("rules", "small", "medium", "cascade", "union")


@dataclass(frozen=True)
class Spec:
    inputs: str
    prerequisites: str
    kinds: str
    applies: str
    cost: str
    limits: str
    output: str
    abstain: str
    version: str = "39b812c/v1"


REGISTRY = {
    "rules": Spec(
        "lines+spans",
        "page_lines",
        "text categories",
        "mapped spans",
        "CPU regex + checks",
        "OCR loss",
        "line,value,kind from scan_page",
        "missing spans",
    ),
    **{
        k: Spec(
            "uncovered fields",
            "rules + cached LoRA probabilities",
            " ".join(KINDS[1:]),
            "parsed values",
            cost,
            "shared input errors, uncalibrated",
            "line,value,kind + route/stages",
            "missing/invalid scores, conflict, low confidence",
        )
        for k, cost in zip(
            ROUTES[1:], ["0.6B", "1.7B", "0.6B + selective 1.7B", "both full"]
        )
    },
    "spatial": Spec(
        "lines+boxes",
        "scan_text_inputs",
        "identifier",
        "adjacent label",
        "CPU geometry",
        "neighbor ambiguity",
        "scan_page boxes/source",
        "OCR failure or ambiguous location",
    ),
    "layout": Spec(
        "words",
        "validated profiles",
        "configured",
        "anchor match",
        "CPU candidate search",
        "shift",
        "layout_modules.apply hits",
        "unstable anchors",
    ),
    "archive": Spec(
        "normalized fields",
        "fit + dimensions",
        "invoice targets/registry",
        "Letter or BRREG",
        "CPU + adapter",
        "same template",
        "route mode/boxes",
        "default on conflict",
    ),
    "phrases": Spec(
        "text",
        "compile_dictionaries",
        "configured",
        "word boundaries",
        "index + lookup",
        "variants",
        "phrase_index spans",
        "invalid dictionary",
    ),
    "indirect": Spec(
        "lines",
        "aligned boxes",
        "role/context/age",
        "row or adjacent",
        "CPU scan",
        "columns",
        "indirect suggestions",
        "incomplete triad",
    ),
    "editor": Spec(
        "numbered lines",
        "local model",
        "text categories",
        "chunks",
        "local inference",
        "schema and quote errors",
        "model_contract matches",
        "timeout or invalid reply",
    ),
}


def read(path):
    return json.loads(path.read_bytes())


@dataclass
class Result:
    masks: dict
    stages: dict
    reasons: set
    route: str


class Replay:
    def __init__(self, root, group="dev"):
        self.cache = {
            k: read(root / "cascade" / f"{group}{k}.json")["pred"]
            for k in ("0.6B", "1.7B", "select1.7B")
        }

    def score(self, k, s):
        p = self.cache[k][s]
        if (
            len(p) != 7
            or not all(math.isfinite(x) and 0 <= x <= 1 for x in p)
            or abs(sum(p) - 1) > 0.01
        ):
            raise ValueError("invalid scores")
        return p

    def run(self, fields, rules, route):
        masks = {(i, v): k for i, v, k in rules}
        result = Result(masks, {}, set(), route)
        for i, s, v, covered in fields:
            if (i, v) in masks or route == "rules":
                continue
            if covered:
                raise ValueError("inconsistent mandatory masks")

            def get(k):
                result.stages.setdefault(k, set()).add(s)
                return self.score(k, s)

            a = None if route == "medium" else get("0.6B")
            b = None
            if route in ("medium", "union"):
                b = get("1.7B")
            if route == "cascade" and policy.escalate(s, a):
                b = get("select1.7B")
            if b and a and policy.top(a) != policy.top(b):
                result.reasons.add("conflict")
            if max(b or a) < 0.99:
                result.reasons.add("uncertain")
            if route == "cascade":
                label = policy.decide(s, a, b)
            elif route == "medium":
                label = policy.top(b)
            else:
                label = policy.top(a) or (policy.top(b) if b else 0)
            if label:
                masks[i, v] = KINDS[label]
        if not masks:
            result.reasons.add("empty")
        return result
