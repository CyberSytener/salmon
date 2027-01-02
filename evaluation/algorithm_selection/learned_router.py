"""A cost-sensitive stump. Fit only on development folds."""

from oracle import loss, total
from portfolio import ROUTES
from statistics import median


def fit(samples):
    def leaf(rows):
        return min(
            (loss(total([y[k] for x, y in rows])), k) for k in ROUTES if k != "rules"
        )

    base, k = leaf(samples)
    winner = lambda x: k
    for key in samples[0][0]:
        t = median(x[key] for x, y in samples)
        left = [r for r in samples if r[0][key] <= t]
        right = [r for r in samples if r[0][key] > t]
        if min(len(left), len(right)) < 25:
            continue
        a, l = leaf(left)
        b, h = leaf(right)
        value = tuple(i + j for i, j in zip(a, b))
        if value < base:
            base = value
            winner = lambda x, key=key, t=t, l=l, h=h: l if x[key] <= t else h
    return winner
