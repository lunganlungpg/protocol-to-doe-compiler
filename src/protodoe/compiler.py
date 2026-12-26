"""From a protocol to a layout, a model, a skeleton analysis and a list of problems."""

from __future__ import annotations

import copy
import csv
import io
from dataclasses import dataclass, field

import numpy as np

from .language import Protocol, chain, plural, read
from .structure import Source, Stratum, allocate, sources, strata


class Unclear(ValueError):
    """The text leaves questions open, and strict mode does not allow assumptions."""


@dataclass
class Finding:
    severity: str  # "error", "warning" or "note"
    text: str


@dataclass
class Plan:
    protocol: Protocol
    strata: list[Stratum]
    levels: dict[str, np.ndarray]
    sources: list[Source]
    residual_df: dict[str, int]
    findings: list[Finding] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(f.severity == "error" for f in self.findings)

    def home(self, s: Source) -> str:
        """The stratum that holds most of the information about an effect."""
        return max(s.efficiency, key=s.efficiency.get) if s.efficiency else ""

    # --- outputs --------------------------------------------------------------------------

    def table(self) -> dict[str, list]:
        """One row for each observation: numbers of the units and levels of the treatments."""
        out: dict[str, list] = {}
        for f in self.strata:
            if f.name == "row:column":
                continue
            up = next((g for g in self.strata if g.name in f.parents), None)
            base = up.index if up is not None else np.zeros(len(f.index), int)
            per = f.count // (up.count if up is not None else 1)
            out[f.name] = [int(x) + 1 for x in (f.index - base * per)]
        for t, a in self.levels.items():
            out[t] = [self.protocol.treatments[t].levels[i] for i in a]
        return out

    def csv(self) -> str:
        t, f = self.table(), io.StringIO()
        w = csv.writer(f, lineterminator="\n")
        w.writerow([k.replace(" ", "_") for k in t])
        w.writerows(zip(*t.values()))
        return f.getvalue()

    def _random(self) -> list[Stratum]:
        return [f for f in self.strata[:-1] if f.count > 1]

    def lme4(self, response: str = "y") -> str:
        fixed = " * ".join(t.replace(" ", "_") for t in self.levels) or "1"
        r = "".join(f" + (1 | {f.label.replace(' ', '_')})" for f in self._random())
        return f"{response} ~ {fixed}{r}"

    def aov(self, response: str = "y") -> str:
        fixed = " * ".join(t.replace(" ", "_") for t in self.levels) or "1"
        names = [f for f in self.strata if f.name != "row:column"]
        path = "/".join(f.name.replace(" ", "_") for f in names if f.name not in ("row", "column"))
        if any(f.name == "row" for f in names):
            path = f"{path}/(row * column)" if path else "row * column"
        elif "/" in path:
            path = path.rsplit("/", 1)[0]  # the smallest unit is the residual
        else:
            return f"aov({response} ~ {fixed})"
        return f"aov({response} ~ {fixed} + Error({path}))"

    def anova(self) -> list[dict]:
        """The skeleton analysis of variance."""
        rows = []
        for f in self.strata:
            rows.append(dict(stratum=f.name, source="", df=f.df, share=None))
            for s in self.sources:
                if s.efficiency.get(f.name, 0) > 1e-6:
                    rows.append(
                        dict(stratum=f.name, source=s.term, df=s.df, share=s.efficiency[f.name])
                    )
            rows.append(
                dict(stratum=f.name, source="residual", df=self.residual_df[f.name], share=None)
            )
        return rows

    def report(self) -> str:
        p, out = self.protocol, []
        out.append("I read:")
        out += [f"  {x}" for x in describe(p)]
        if p.questions:
            out.append("Open questions:")
            out += [f"  {q}" for q in p.questions]
        out.append("Skeleton analysis of variance:")
        for r in self.anova():
            name = f"  {r['stratum']}" if not r["source"] else f"      {r['source']}"
            share = (
                ""
                if r["share"] is None or r["share"] > 1 - 1e-6
                else f"   {100 * r['share']:.0f} % of the information"
            )
            out.append(f"{name:<34}{r['df']:>5}{share}")
        out.append("Model:")
        out += [f"  {self.lme4()}", f"  {self.aov()}"]
        out.append("Findings:")
        out += [f"  {f.severity}: {f.text}" for f in self.findings] or ["  none"]
        return "\n".join(out)

    def mermaid(self) -> str:
        """The Hasse diagram of the units, with the treatments that sit on them."""
        ident = {f.name: f"u{i}" for i, f in enumerate(self.strata)}
        out = ["flowchart TD", '  m["mean<br/>1 | 1"]']
        for f in self.strata:
            out.append(f'  {ident[f.name]}["{f.name}<br/>{f.count} | {f.df}"]')
            out += [f"  {ident[q] if q else 'm'} --- {ident[f.name]}" for q in (f.parents or [""])]
        for i, s in enumerate(self.sources):
            if home := self.home(s):
                out.append(f'  t{i}(["{s.term}<br/>{s.df} df"]) -.-> {ident[home]}')
        return "\n".join(out) + "\n"

    def spec(self, design: str = "design.csv") -> str:
        """A specification for doe-unit-test, which tests the design table on every push."""
        q = '"'
        units = {f.name for f in self.strata} - {"row:column"}
        lines = [
            f'design = "{design}"',
            f'fixed = "{" * ".join(t.replace(" ", "_") for t in self.levels)}"',
            "random = [" + ", ".join(q + f.label.replace(" ", "_") + q for f in self._random()) + "]",
            f"factors = {sorted((units | set(self.levels)) and [x.replace(' ', '_') for x in units | set(self.levels)])}".replace("'", q),
            "", "[check]", "estimable = true", "", "[check.error_df]",
        ]  # fmt: skip
        lines += [f'"{s.term.replace(" ", "_")}" = 5' for s in self.sources if ":" not in s.term]
        return "\n".join(lines) + "\n"


def describe(p: Protocol) -> list[str]:
    out = []
    for name in chain(p)[::-1]:
        u = p.units[name]
        k = f"{u.count} {plural(name) if u.count != 1 else name}"
        out.append(
            k
            + (f" in each {u.within}" if u.within else "")
            + (" (only measured)" if u.sample else "")
        )
    if "row" in p.units and "column" in p.units:
        w = p.units["row"].within
        out.append(
            f"{p.units['row'].count} rows and {p.units['column'].count} columns"
            + (f" in each {w}" if w else "")
        )
    for t in p.treatments.values():
        where = "cells of the grid" if t.unit == "row:column" else plural(t.unit or "nothing")
        out.append(
            f"{t.name} with {len(t.levels)} levels ({', '.join(t.levels[:6])}{', ...' if len(t.levels) > 6 else ''}), assigned to {where}"
        )
    return out


def compile_protocol(
    text: str | Protocol, seed: int = 1, strict: bool = False, min_df: int = 5
) -> Plan:
    """Compile plain English, or a Protocol, into a plan. The plan holds all problems found."""
    p = read(text) if isinstance(text, str) else text
    if strict and p.questions:
        raise Unclear("\n".join(p.questions))
    if not p.units:
        raise Unclear(
            "no units were found: say for example 'There are 6 benches with 4 pots each.'"
        )
    if not p.treatments:
        raise Unclear("no treatments were found: say for example 'We compare 4 varieties.'")
    s = strata(p)
    level = allocate(p, s, np.random.default_rng(seed))
    src, residual = sources(p, s, level)
    plan = Plan(p, s, level, src, residual)
    plan.findings = _verify(plan, min_df)
    return plan


def _verify(plan: Plan, min_df: int) -> list[Finding]:
    p, out = plan.protocol, []
    small = plan.strata[-1].name
    for t in p.treatments.values():
        if t.name not in plan.levels:
            out.append(Finding("error", f"{t.name} is assigned to nothing that can be laid out"))
    for s in plan.sources:
        if s.df < s.wanted_df:
            units = {f.name: f.count for f in plan.strata}
            names = s.term.split(":")
            where = {p.treatments[t].unit for t in names}
            u = where.pop() if len(where) == 1 else None
            lack = f": {units[u]} {plural(u)} are too few for it" if u and u in units else ""
            what = (
                "cannot be separated from other effects"
                if s.df == 0
                else f"has only {s.df} of {s.wanted_df} degrees of freedom"
            )
            out.append(Finding("error", f"{s.term} {what}{lack}"))
        if not s.df:
            continue
        home = plan.home(s)
        df = s.error_df[home]
        if df == 0:
            out.append(Finding("error", f"{s.term} cannot be tested: it is confounded with {plural(home)}, and no degrees of freedom are left between {plural(home)}"
                               + (f". More {plural(small)} do not help" if home != small else "")))  # fmt: skip
        elif df < min_df:
            out.append(
                Finding(
                    "warning",
                    f"{s.term} is tested with {df} error degrees of freedom between {plural(home)}",
                )
            )
        if s.lowest[home] < 1e-7:
            out.append(
                Finding(
                    "error",
                    f"some comparisons of {s.term} cannot be made between {plural(home)} at all: the layout is not connected",
                )
            )
        elif s.efficiency[home] < 1 - 1e-6:
            rest = ", ".join(
                f"{100 * v:.0f} % between {plural(k)}" for k, v in s.efficiency.items() if k != home
            )
            out.append(
                Finding(
                    "note",
                    f"{100 * s.efficiency[home]:.0f} % of the information about {s.term} lies between {plural(home)}, {rest}. Use a mixed model",
                )
            )
    for t in p.treatments.values():
        if t.unit and t.unit != small and t.name in plan.levels:
            inner = [
                plural(f.name)
                for f in plan.strata
                if f.count > next(g.count for g in plan.strata if g.name == t.unit)
            ]
            out.append(
                Finding(
                    "note",
                    f"the replicates of {t.name} are {plural(t.unit)}, not {' or '.join(inner)}",
                )
            )
    if len(plan.strata) == 1 and plan.strata[0].count > 1:
        out.append(
            Finding("note", "there are no blocks: differences between places go into the error")
        )
    return out


def how_many(text: str | Protocol, min_df: int = 5, largest: int = 60) -> tuple[str, int] | None:
    """The smallest number of the largest units with enough error degrees of freedom."""
    p = copy.deepcopy(read(text) if isinstance(text, str) else text)
    order = chain(p)
    if not order:
        return None
    root = p.units[order[-1]]
    for count in range(max(root.count, 1), largest + 1):
        root.count = count
        try:
            plan = compile_protocol(p, min_df=min_df)
        except ValueError:
            return None
        if not any(f.severity in ("error", "warning") for f in plan.findings):
            return root.name, root.count
    return None
