"""Small statistics helpers for the experiments: confidence intervals and calibration."""

from __future__ import annotations

import math
import random
from collections.abc import Sequence


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion k/n (sensible for small n and 0 or n)."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def paired_bootstrap(
    a: Sequence[float], b: Sequence[float], n_boot: int = 10_000, seed: int = 13
) -> tuple[float, float, float]:
    """Mean of (b - a) over paired items and its 95% percentile bootstrap interval."""
    if len(a) != len(b):
        raise ValueError("eşleştirilmiş örnekler aynı uzunlukta olmalı")
    if not a:
        return (math.nan, math.nan, math.nan)
    diff = [y - x for x, y in zip(a, b, strict=True)]
    rng = random.Random(seed)
    n = len(diff)
    means = sorted(sum(diff[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return (sum(diff) / n, means[int(0.025 * n_boot)], means[int(0.975 * n_boot) - 1])


def reliability_bins(
    conf: Sequence[float], correct: Sequence[bool], n_bins: int = 10
) -> list[dict[str, float]]:
    """Equal-width bins over [0, 1]: count, mean confidence and accuracy per non-empty bin."""
    bins: list[list[tuple[float, bool]]] = [[] for _ in range(n_bins)]
    for c, y in zip(conf, correct, strict=True):
        bins[min(n_bins - 1, max(0, int(c * n_bins)))].append((c, y))
    out = []
    for i, b in enumerate(bins):
        if b:
            out.append(
                {
                    "alt": i / n_bins,
                    "ust": (i + 1) / n_bins,
                    "n": len(b),
                    "guven": sum(c for c, _ in b) / len(b),
                    "dogruluk": sum(y for _, y in b) / len(b),
                }
            )
    return out


def ece(conf: Sequence[float], correct: Sequence[bool], n_bins: int = 10) -> float:
    """Expected calibration error: bin-weighted |accuracy - confidence|."""
    n = len(conf)
    if n == 0:
        return math.nan
    return sum(b["n"] / n * abs(b["dogruluk"] - b["guven"]) for b in reliability_bins(conf, correct, n_bins))


def brier(conf: Sequence[float], correct: Sequence[bool]) -> float:
    n = len(conf)
    return sum((c - float(y)) ** 2 for c, y in zip(conf, correct, strict=True)) / n if n else math.nan


def fit_platt(
    x: Sequence[float], y: Sequence[bool], iters: int = 2000, lr: float = 0.5
) -> tuple[float, float]:
    """Logistic regression p = sigmoid(a*x + b) by gradient descent (one feature, no deps)."""
    a, b = 1.0, 0.0
    n = len(x)
    for _ in range(iters):
        ga = gb = 0.0
        for xi, yi in zip(x, y, strict=True):
            p = 1 / (1 + math.exp(-(a * xi + b)))
            ga += (p - yi) * xi
            gb += p - yi
        a -= lr * ga / n
        b -= lr * gb / n
    return a, b


def platt(a: float, b: float, x: float) -> float:
    return 1 / (1 + math.exp(-(a * x + b)))


def fit_isotonic(x: Sequence[float], y: Sequence[bool]) -> list[tuple[float, float]]:
    """Pool-adjacent-violators: a non-decreasing step function, as (upper x, value) steps."""
    pts = sorted(zip(x, (float(v) for v in y), strict=True))
    blocks: list[list[float]] = []  # [sum_y, count, max_x]
    for xi, yi in pts:
        blocks.append([yi, 1.0, xi])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            s, c, mx = blocks.pop()
            blocks[-1][0] += s
            blocks[-1][1] += c
            blocks[-1][2] = mx
    return [(mx, s / c) for s, c, mx in blocks]


def isotonic(steps: list[tuple[float, float]], x: float) -> float:
    for mx, v in steps:
        if x <= mx:
            return v
    return steps[-1][1] if steps else math.nan
