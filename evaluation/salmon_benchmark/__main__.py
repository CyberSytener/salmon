import argparse, json
from pathlib import Path
from .core import read, validate, inspect, evaluate, check


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["validate", "inspect", "run", "compare", "report"]
    )
    parser.add_argument("paths", nargs="*")
    a = parser.parse_args()
    root = Path(__file__).parent
    paths = a.paths
    m = validate(read(paths[0] if paths else root / "example.json"))

    def score(i):
        return evaluate(
            m, read(paths[i] if len(paths) > i else root / "prediction.json")
        )

    if a.action == "validate":
        out = {"valid": True}
    elif a.action == "inspect":
        out = inspect(m)
    elif a.action == "compare":
        left = score(1)
        right = score(2)
        out = {
            k: right[k] - left[k]
            for k in ("zero", "fn", "extra", "wrong", "public_hits")
        }
    elif a.action == "report":
        out = {"dataset": inspect(m), "results": score(1)}
    else:
        out = score(1)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError, RecursionError) as exc:
        raise SystemExit("Invalid or untrusted benchmark input") from None
