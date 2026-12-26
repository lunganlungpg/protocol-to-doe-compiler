"""Worked examples. `python examples/run.py` rewrites results/ and assets/.

--quick runs small versions and does not touch the stored files.
"""

import json
import sys

import figstyle as fs

import protodoe as P

QUICK = "--quick" in sys.argv
if QUICK:
    fs.save = lambda fig, name: fs.plt.close(fig)
    fs.table = lambda name, rows, digits=5: print(name, rows[0])

HERE = fs.ROOT / "examples" / "protocols"


def last(name):
    return name and ":".join(x.split()[-1] for x in name.split(":"))


def reading():
    """How often does the reader find the right structure?"""
    corpus = json.loads((HERE / "corpus.json").read_text(encoding="utf8"))
    rows, detail = [], []
    for name, items in corpus.items():
        n = {"right": 0, "asks": 0, "silently wrong": 0}
        for c in items:
            p = P.read(c["text"])
            got = ({last(k): [u.count, last(u.within)] for k, u in p.units.items()},
                   {last(k): [len(t.levels), last(t.unit)] for k, t in p.treatments.items()})  # fmt: skip
            want = tuple(
                {last(k): [a, last(b)] for k, (a, b) in c[q].items()}
                for q in ("units", "treatments")
            )
            key = "right" if got == want else "asks" if p.questions else "silently wrong"
            n[key] += 1
            detail.append(dict(set=name, result=key, text=c["text"]))
        rows.append(dict(set=name, protocols=len(items), **n))
    fs.table("reading", rows)
    fs.table("reading_detail", detail)


def layouts():
    """A-efficiency within blocks of the layouts that the compiler finds, and its upper bound."""
    rows = []
    for v, b, k in [(7, 7, 3), (9, 12, 3), (6, 10, 3)] + (
        [] if QUICK else [(13, 13, 4), (16, 20, 4), (12, 12, 5), (20, 15, 8), (24, 12, 8)]
    ):
        plan = P.compile_protocol(f"We compare {v} varieties in {b} blocks of {k} plots.")
        bound = v * (k - 1) / (k * (v - 1))
        rows.append(dict(varieties=v, blocks=b, plots_per_block=k, efficiency=plan.sources[0].harmonic["plot"], bound=bound,
                         percent_of_bound=100 * plan.sources[0].harmonic["plot"] / bound))  # fmt: skip
    fs.table("layouts", rows, 4)


def verdicts():
    rows = []
    for name in ("split_plot", "chambers"):
        text = (HERE / f"{name}.txt").read_text(encoding="utf8")
        plan = P.compile_protocol(text)
        if not QUICK:
            (fs.ROOT / "assets").mkdir(exist_ok=True)
            (fs.ROOT / "assets" / f"{name}.svg").write_text(P.hasse_svg(plan), encoding="utf8")
            (fs.ROOT / "results" / f"{name}.txt").write_text(plan.report() + "\n", encoding="utf8")
        need = P.how_many(text)
        rows += [dict(protocol=name, severity=f.severity, finding=f.text, units_needed=f"{need[1]} x {need[0]}" if need else "")
                 for f in plan.findings]  # fmt: skip
    fs.table("verdicts", rows)


def vocabulary():
    """The word lists of the reader. The web page uses the same file."""
    from protodoe import language as L

    words = {k.lower(): sorted(getattr(L, k)) for k in
             ("UNITS", "TREATMENTS", "SCALE", "STOP", "HOLD", "PLACE", "GIVE", "NOT_GIVING", "TEST", "MEASURE", "SAME")}  # fmt: skip
    words |= {"numbers": L.NUMBERS, "irregular": L.IRREGULAR}
    if not QUICK:
        (fs.ROOT / "results" / "vocabulary.json").write_text(
            json.dumps(words) + "\n", encoding="utf8"
        )


if __name__ == "__main__":
    vocabulary()
    reading()
    layouts()
    verdicts()
