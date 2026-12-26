"""Strata of the units, the layout of the treatments, and where each effect is estimated."""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np

from .language import Protocol, chain


@dataclass
class Stratum:
    name: str  # "bench", "row", "row:column"
    label: str  # with its parents: "greenhouse:bench"
    count: int
    df: int
    index: np.ndarray  # group of every observation
    parents: list[str]


def strata(p: Protocol) -> list[Stratum]:
    """The strata from the largest unit to the smallest. The mean is left out."""
    order = chain(p)[::-1]  # from the largest unit to the smallest
    grid = "row" in p.units and "column" in p.units
    sizes = [p.units[u].count for u in order]
    if grid:
        sizes += [p.units["row"].count, p.units["column"].count]
    n = int(np.prod(sizes)) if sizes else 0
    if not 0 < n <= 5000:
        raise ValueError(f"the protocol has {n} units; between 1 and 5000 are possible")
    axes = np.unravel_index(np.arange(n), sizes)
    out: list[Stratum] = []
    code, label, above, parent = np.zeros(n, int), "", 1, []
    for i, u in enumerate(order):
        code = code * sizes[i] + axes[i]
        label = f"{label}:{u}".strip(":")
        count = above * sizes[i]
        out.append(Stratum(u, label, count, count - above, code.copy(), parent))
        above, parent = count, [u]
    if grid:
        r, c = sizes[-2:]
        row, col = code * r + axes[-2], code * c + axes[-1]
        lab = lambda x: f"{label}:{x}".strip(":")  # noqa: E731
        out.append(Stratum("row", lab("row"), above * r, above * (r - 1), row, parent))
        out.append(Stratum("column", lab("column"), above * c, above * (c - 1), col, parent))
        out.append(Stratum("row:column", lab("row:column"), n, above * (r - 1) * (c - 1),
                           np.arange(n), ["row", "column"]))  # fmt: skip
    return out


def project(index: np.ndarray, A: np.ndarray) -> np.ndarray:
    """Replace every row of A by the mean of its group."""
    count = np.bincount(index).astype(float)
    total = np.zeros((len(count), A.shape[1]))
    np.add.at(total, index, A)
    return (total / count[:, None])[index]


def sweep(s: list[Stratum], A: np.ndarray) -> dict[str, np.ndarray]:
    """The part of A in every stratum. The parts add up to A without its mean."""
    out = {}
    done = {"": np.repeat(A.mean(0, keepdims=True), len(A), 0)}
    for f in s:
        up = f.parents
        if len(up) == 2:  # cells of a grid
            r, c = (next(x for x in s if x.name == k) for k in up)
            base = r.parents[0] if r.parents else ""
            out[f.name] = A - done[r.name] - done[c.name] + done[base]
        else:
            done[f.name] = project(f.index, A)
            out[f.name] = done[f.name] - done[up[0] if up else ""]
    return out


def allocate(p: Protocol, s: list[Stratum], rng: np.random.Generator) -> dict[str, np.ndarray]:
    """A randomised layout. Treatments with the same unit form a factorial.

    Combinations are spread as evenly as possible over all larger units and over the
    treatments that sit on them, by exchanges that lower the squared concurrences.
    """
    level: dict[str, np.ndarray] = {}
    for f in s:
        here = [t for t in p.treatments.values() if t.unit == f.name]
        if not here:
            continue
        combos = list(itertools.product(*(range(len(t.levels)) for t in here)))
        k, m = len(combos), f.count
        first = np.unique(f.index, return_index=True)[1]  # one observation of each unit
        groups = [g.index[first] for g in s if g.count < m and _contains(s, g, f)]
        if level:
            groups.append(
                np.unique(
                    np.stack([v[first] for v in level.values()], 1), axis=0, return_inverse=True
                )[1].ravel()
            )
        starts = [np.arange(m) % k]
        if f.name == "row:column":  # begin with a cyclic square
            r, c = (next(g for g in s if g.name == q) for q in ("row", "column"))
            square = (r.index + c.index)[first] % k
            if np.ptp(np.bincount(square, minlength=k)) <= (m % k > 0):
                starts.append(square)
        a = min(
            (_spread(x, groups, k, rng) for x in starts), key=lambda x: _concurrence(x, groups, k)
        )
        a = rng.permutation(k)[a]
        a = a[_shuffle(s, f, first, rng)]
        full = a[np.unique(f.index, return_inverse=True)[1]]
        for i, t in enumerate(here):
            level[t.name] = np.array([c[i] for c in combos])[full]
    return level


def _concurrence(a: np.ndarray, groups: list[np.ndarray], k: int) -> float:
    total = 0.0
    for g in groups:
        M = np.zeros((g.max() + 1, k))
        np.add.at(M, (g, a), 1)
        total += float(((M.T @ M) ** 2).sum())
    return total


def _contains(s: list[Stratum], g: Stratum, f: Stratum) -> bool:
    up, seen = list(f.parents), []
    while up:
        x = up.pop()
        seen.append(x)
        up += next(q for q in s if q.name == x).parents
    return g.name in seen


def _spread(a: np.ndarray, groups: list[np.ndarray], k: int, rng, tries: int = 6000) -> np.ndarray:
    """Exchange pairs of units while the sum of squared concurrences falls."""
    if k == 1 or not groups:
        return a
    N = []
    for g in groups:
        M = np.zeros((g.max() + 1, k))
        np.add.at(M, (g, a), 1)
        N.append(M)
    C = [M.T @ M for M in N]
    a = a.copy()
    for i, j in rng.integers(0, len(a), (tries, 2)):
        if a[i] == a[j]:
            continue
        gain, new = 0.0, []
        for g, M, S in zip(groups, N, C):
            if g[i] == g[j]:
                new.append(None)
                continue
            u, v = M[g[i]].copy(), M[g[j]].copy()
            u2, v2 = u.copy(), v.copy()
            u2[a[i]] -= 1
            u2[a[j]] += 1
            v2[a[j]] -= 1
            v2[a[i]] += 1
            D = np.outer(u2, u2) - np.outer(u, u) + np.outer(v2, v2) - np.outer(v, v)
            gain += float((2 * S * D + D * D).sum())
            new.append((u2, v2, D))
        if gain < 0:
            for g, M, S, q in zip(groups, N, C, new):
                if q:
                    M[g[i]], M[g[j]] = q[0], q[1]
                    S += q[2]
            a[i], a[j] = a[j], a[i]
    return a


def _shuffle(s: list[Stratum], f: Stratum, first: np.ndarray, rng) -> np.ndarray:
    """A random permutation of the units of f that respects the larger units."""
    if len(f.parents) == 2:  # permute rows and columns of every grid
        r, c = (next(x for x in s if x.name == k) for k in f.parents)
        base = r.parents[0] if r.parents else None
        b = next(x for x in s if x.name == base).index if base else np.zeros(len(f.index), int)
        out = np.arange(len(f.index))
        for g in np.unique(b):
            at = np.where(b == g)[0].reshape(len(np.unique(r.index[b == g])), -1)
            out[at.ravel()] = at[rng.permutation(at.shape[0])][
                :, rng.permutation(at.shape[1])
            ].ravel()
        return out
    keys = []
    name = f.name
    while name:
        g = next(x for x in s if x.name == name)
        keys.append(rng.random(g.count)[g.index[first]])
        name = g.parents[0] if g.parents else ""
    # sort by random keys, largest unit first: moves whole units together with their content
    target = np.lexsort(keys)
    return target


@dataclass
class Source:
    term: str
    df: int
    wanted_df: int
    efficiency: dict[str, float]  # stratum -> share of the information
    error_df: dict[str, int]
    lowest: dict[str, float]  # smallest canonical efficiency factor in each stratum
    harmonic: dict[str, float]  # their harmonic mean, the A-efficiency within the stratum


def sources(p: Protocol, s: list[Stratum], level: dict[str, np.ndarray], order: int = 3):
    """Every treatment effect with the strata that hold its information."""
    names = [t for t in p.treatments if t in level]
    bases, wanted = {}, {}
    n = len(s[-1].index)
    used = np.ones((n, 1)) / n**0.5
    for k in range(1, min(order, len(names)) + 1):
        for term in itertools.combinations(names, k):
            code = np.zeros(n, int)
            for t in term:
                code = code * len(p.treatments[t].levels) + level[t]
            X = (code[:, None] == np.unique(code)[None]).astype(float)
            X -= used @ (used.T @ X)
            U, d, _ = np.linalg.svd(X, full_matrices=False)
            B = U[:, d > 1e-8 * max(1.0, d[0] if len(d) else 1.0)]
            used = np.hstack([used, B])
            bases[":".join(term)] = B
            wanted[":".join(term)] = int(np.prod([len(p.treatments[t].levels) - 1 for t in term]))
    everything = np.hstack(list(bases.values())) if bases else np.zeros((n, 0))
    parts = sweep(s, everything)
    residual = {f.name: f.df - _rank(parts[f.name]) for f in s}
    out, at = [], 0
    for term, B in bases.items():
        d = B.shape[1]
        share, lowest, harmonic = {}, {}, {}
        for f in s:
            Q = parts[f.name][:, at : at + d]
            v = float((Q * Q).sum() / d) if d else 0.0
            if v > 1e-9:
                share[f.name] = v
                e = np.linalg.eigvalsh(Q.T @ Q)
                lowest[f.name] = float(max(e[0], 0))
                harmonic[f.name] = float(d / np.sum(1 / e)) if e[0] > 1e-9 else 0.0
        at += d
        out.append(
            Source(term, d, wanted[term], share, {k: residual[k] for k in share}, lowest, harmonic)
        )
    return out, residual


def _rank(A: np.ndarray) -> int:
    if not A.shape[1]:
        return 0
    d = np.linalg.svd(A, compute_uv=False)
    return int((d > 1e-7).sum())
