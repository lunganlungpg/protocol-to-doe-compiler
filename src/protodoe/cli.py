"""doe-compile protocol.txt: print the plan, optionally write all files."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main(argv=None) -> int:
    """Returns 0 for a sound design, 1 if it has errors and 2 if the text is unclear."""
    from .compiler import Unclear, compile_protocol, how_many
    from .diagram import hasse_svg

    a = argparse.ArgumentParser(prog="doe-compile", description="Compile a protocol into a design.")
    a.add_argument("protocol", help="text file, or - for standard input")
    a.add_argument("--strict", action="store_true", help="refuse texts that need assumptions")
    a.add_argument("--seed", type=int, default=1, help="seed of the randomisation")
    a.add_argument("--out", help="write design.csv, hasse.svg and design.doe.toml here")
    q = a.parse_args(argv)
    text = sys.stdin.read() if q.protocol == "-" else Path(q.protocol).read_text(encoding="utf8")
    try:
        plan = compile_protocol(text, q.seed, q.strict)
    except Unclear as e:
        print(e, file=sys.stderr)
        return 2
    print(plan.report())
    if not plan.ok and (h := how_many(text)):
        print(
            f"With {h[1]} of the {h[0]} units every effect has at least 5 error degrees of freedom."
        )
    if q.out:
        d = Path(q.out)
        d.mkdir(parents=True, exist_ok=True)
        (d / "design.csv").write_text(plan.csv(), encoding="utf8")
        (d / "hasse.svg").write_text(hasse_svg(plan), encoding="utf8")
        (d / "design.doe.toml").write_text(plan.spec(), encoding="utf8")
    return 0 if plan.ok else 1
