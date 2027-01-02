"""Paired within-development diagnostics."""

import numpy as np


def quantile(a):
    return np.percentile(a, [50, 95]).round(4).tolist()


def paired(rows, base):
    rng = np.random.default_rng(42)
    delta = np.array(
        [
            [b["bad"] - r["bad"], r["extra"] - b["extra"], r["miss"] - b["miss"]]
            for r, b in zip(rows, base, strict=True)
        ]
    )
    means = np.array(
        [
            delta[rng.integers(len(rows), size=len(rows))].mean(axis=0)
            for _ in range(2000)
        ]
    )
    return dict(
        zip(
            ("zero_gain", "extra_delta", "miss_delta"),
            np.percentile(means, [2.5, 97.5], axis=0).round(5).T.tolist(),
        )
    )


def no_language(x):
    return {k: v for k, v in x.items() if k not in ("cyr", "en", "no")}
