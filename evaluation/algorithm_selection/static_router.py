from features import region
from portfolio import policy


def choose(x):
    return "cascade" if x["label"] >= 0.5 else "union"


def local(s):
    return (
        "cascade" if policy.metadata(s) else "union" if region(s)["label"] else "small"
    )
