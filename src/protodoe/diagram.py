"""The Hasse diagram of a plan as SVG."""

from __future__ import annotations

from .compiler import Plan


def hasse_svg(plan: Plan) -> str:
    """Units on the left, from large to small; each effect points to its error stratum."""
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;")  # noqa: E731
    depth = {"": 0}
    for f in plan.strata:
        depth[f.name] = 1 + max(depth[q] for q in (f.parents or [""]))
    step, x0, w = 78, 150, 132
    x = {"": x0} | {f.name: x0 for f in plan.strata}
    if "row" in x:
        x["row"], x["column"] = x0 - 76, x0 + 76
    y = {k: 36 + step * d for k, d in depth.items()}
    out, box = [], []

    def node(name, title, count, df):
        box.append(
            f'<rect x="{x[name] - w / 2}" y="{y[name] - 20}" width="{w}" height="40" rx="5" fill="#f1f0ec" stroke="#8a8a8a"/>'
            f'<text x="{x[name]}" y="{y[name] - 3}" text-anchor="middle" font-weight="600">{esc(title)}</text>'
            f'<text x="{x[name]}" y="{y[name] + 13}" text-anchor="middle" fill="#5f5f5f">{count} units, {df} df</text>'
        )

    node("", "mean", 1, 1)
    for f in plan.strata:
        node(f.name, f.name, f.count, f.df)
        for q in f.parents or [""]:
            out.append(
                f'<line x1="{x[q]}" y1="{y[q] + 20}" x2="{x[f.name]}" y2="{y[f.name] - 20}" stroke="#8a8a8a" stroke-width="1.5"/>'
            )
    seen: dict[str, int] = {}
    left = 320
    widest = left
    for s in plan.sources:
        home = plan.home(s)
        if not home:
            continue
        k = seen.get(home, 0)
        seen[home] = k + 1
        bad = s.error_df[home] == 0
        color = "#e0601f" if bad else "#257de0"
        wide = 18 + 7.2 * max(len(s.term), 12)
        at = left + sum(
            18 + 7.2 * max(len(t.term), 12) + 12
            for t in plan.sources[: plan.sources.index(s)]
            if plan.home(t) == home
        )
        yy = y[home]
        if k == 0:
            out.append(
                f'<line x1="{at}" y1="{yy}" x2="{x[home] + w / 2}" y2="{yy}" stroke="{color}" stroke-width="1.5" stroke-dasharray="5 4"/>'
            )
        note = "no error term" if bad else f"{s.df} df, error {s.error_df[home]}"
        box.append(
            f'<rect x="{at}" y="{yy - 20}" width="{wide}" height="40" rx="20" fill="#fff" stroke="{color}" stroke-width="1.5"/>'
            f'<text x="{at + wide / 2}" y="{yy - 3}" text-anchor="middle" font-weight="600" fill="{color}">{esc(s.term)}</text>'
            f'<text x="{at + wide / 2}" y="{yy + 13}" text-anchor="middle" fill="#5f5f5f">{note}</text>'
        )
        widest = max(widest, at + wide)
    height = max(y.values()) + 36
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {widest + 14:.0f} {height}" width="{widest + 14:.0f}" height="{height}" role="img" aria-label="Hasse diagram">'
        f'<rect width="100%" height="100%" fill="#fff"/><g font-family="system-ui, sans-serif" font-size="12" fill="#191919">'
        + "".join(out + box)
        + "</g></svg>\n"
    )
