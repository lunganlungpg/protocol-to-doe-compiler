"""Read a protocol in plain English with a small vocabulary and a few fixed rules.

This is not a language model. The reader looks for amounts ("6 benches"), for words such as
"each" and "per", and for the words between them. A sentence that yields nothing is
returned in `unread`, and everything that had to be assumed is returned in `assumed`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

UNITS = set(
    "block replicate replication rep plot subplot strip bed row column field farm site location orchard tree "
    "plant seedling pot tray bench table shelf rack greenhouse house glasshouse compartment "
    "chamber cabinet incubator oven room cage pen barn stable tank aquarium pond fish pig cow "
    "sheep hen chick mouse rat animal calf litter leaf root fruit dish plate well flask bottle "
    "jar batch day week net hive meadow pasture paddock half zone bay pallet crate box bag "
    "sample core vial tube subject patient person volunteer hospital ward class school pupil "
    "machine wafer lot coupon panel loaf cake basket branch shoot".split()
)
TREATMENTS = set(
    "variety cultivar genotype hybrid line clone rootstock family strain isolate inoculum species "
    "fertiliser fertilizer nitrogen phosphorus potassium lime manure compost mulch irrigation "
    "water temperature humidity light shade salinity ph co2 diet feed ration drug dose vaccine "
    "herbicide fungicide insecticide pesticide biocontrol substrate soil tillage spacing density "
    "pruning recipe treatment method training rate seed cover fern additive supplement".split()
)
SCALE = "level rate dose type kind regime setting concentration amount treatment".split()
STOP = set(
    "the a an of in on per with and or for to from by at is are be was were can may must has have "
    "had will we our it they there that this which while whereas but then only each every all both "
    "one single whole entire within between across over into inside under before after so if than as "
    "compare compared compares test tested tests study studied investigate evaluate evaluated "
    "examine vary get gets receive receives given hold holds held contain contains consist consists "
    "divided split house houses cover covers carry carries stand stands sit placed arranged grouped "
    "kept put grown grow planted sown sprayed spread applied apply assigned assign allocated "
    "randomised randomized changed change set controlled regulated fed inoculated measured measure "
    "harvest harvested weigh weighed sample sampled score scored record recorded laid out use uses "
    "used own rent raise random contained carried held received factor factors fixed imposed switched played supplied "
    "broadcast differ differs varies processed baked mown grazed available marked eat eats taste tastes "
    "random randomly at total exactly either been do does not no more also "
    "replicated repeated times containing holding separately independently treated".split()
)  # fmt: skip
HOLD = set(
    "has have hold holds held contain contains containing holding consist consists divided split "
    "house houses cover covers carry carries contained carried with".split()
)
PLACE = set("in on per within inside from across over into at under of for among between".split())
GIVE = set(
    "applied apply assigned assign allocated allocate randomised randomized changed change set "
    "given give controlled regulated varied adjusted sprayed spread planted sown grown fed used "
    "inoculated treated compared placed put imposed switched played supplied broadcast fixed "
    "differ differs varies received whole entire individual single".split()
)
NOT_GIVING = {"whole", "entire", "individual", "single", "used", "placed", "put", "compared"}
TEST = set(
    "compare compared compares comparing test tested tests testing study studied investigate "
    "evaluate evaluated examine examined vary".split()
)
MEASURE = set("measure measured harvest harvested weigh weighed sample sampled score scored "
              "record recorded pick picked cut".split())  # fmt: skip
# numbers with these are measurements ("30 °C", "plots of 10 m2"), not amounts of something
MEASURED = (
    r"(?<![\w.])\d+(?:\.\d+)?\s*(?:°\s*[cf]?|degrees?(?:\s+(?:celsius|c))?|%|percent|per cent|ppm|ppb|lux|"
    r"(?:[munµ]?(?:g|mol|l|m)|kg|cm|km|dm|ha|t|c|h|hours?|min|minutes?)(?:2|3|²|³)?)(?![\w-])"
    r"(?:\s*/\s*\w+)?"
)
SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = dict(
    zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10))
)
NUMBERS = {w: i for i, w in enumerate(SMALL)} | TENS | {"dozen": 12, "hundred": 100}
IRREGULAR = {"leaves": "leaf", "halves": "half", "mice": "mouse", "calves": "calf", "loaves": "loaf",
             "shelves": "shelf", "aquaria": "aquarium", "inocula": "inoculum"}  # fmt: skip
SAME = {"species", "series", "sheep", "fish", "ph"}


@dataclass
class Unit:
    name: str
    count: int = 0  # number inside one unit of `within`, or in total
    within: str | None = None
    sample: bool = False  # only measured, never treated


@dataclass
class Treatment:
    name: str
    levels: list[str]
    unit: str | None = None


@dataclass
class Protocol:
    units: dict[str, Unit] = field(default_factory=dict)
    treatments: dict[str, Treatment] = field(default_factory=dict)
    assumed: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> Protocol:
        """Build a protocol from data, for example from the answer of a language model."""
        p = cls()
        for u in d["units"]:
            p.units[u["name"]] = Unit(
                u["name"], int(u["count"]), u.get("within"), bool(u.get("sample"))
            )
        for t in d["treatments"]:
            p.treatments[t["name"]] = Treatment(t["name"], [str(x) for x in t["levels"]], t["unit"])
        for u in p.units.values():
            if u.within and u.within not in p.units:
                raise ValueError(f"unknown unit '{u.within}'")
        for t in p.treatments.values():
            if t.unit != "row:column" and t.unit not in p.units:
                raise ValueError(f"unknown unit '{t.unit}'")
        return p

    @property
    def questions(self) -> list[str]:
        """Everything that should be answered before the result is trusted."""
        return (
            [f"not understood: {s}" for s in self.unread]
            + [f"assumed: {s}" for s in self.assumed]
            + [f"check: {s}" for s in self.warnings]
        )


@dataclass
class Mention:
    kind: str  # "amount", "each", "choice" (one of five isolates), "bare"
    noun: str
    number: int
    start: int  # token positions
    end: int


def singular(noun: str) -> str:
    """'growth chambers' becomes 'growth chamber'."""
    *front, last = noun.split()
    if last in IRREGULAR:
        last = IRREGULAR[last]
    elif last in SAME:
        pass
    elif last.endswith("ies") and len(last) > 4:
        last = last[:-3] + "y"
    elif re.search(r"(ch|sh|x|ss)es$", last):
        last = last[:-2]
    elif last.endswith("s") and not last.endswith(("ss", "us", "is")):
        last = last[:-1]
    return " ".join([*front, last])


def plural(noun: str) -> str:
    if noun == "row:column":
        return "cells of the grid"
    back = {v: k for k, v in IRREGULAR.items()}
    *front, last = noun.split()
    if last in back:
        last = back[last]
    elif last.endswith("y") and last[-2] not in "aeiou":
        last = last[:-1] + "ies"
    elif last not in SAME:
        last += "es" if re.search(r"(ch|sh|x|ss)$", last) else "s"
    return " ".join([*front, last])


def value(token: str) -> int | None:
    if token.isdigit():
        return int(token)
    if token in NUMBERS:
        return NUMBERS[token]
    a, _, b = token.partition("-")
    return TENS[a] + NUMBERS[b] if a in TENS and b in NUMBERS else None


def sentences(text: str) -> list[str]:
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", re.sub(r"\s+", " ", text.strip()))  # 1,200 plants
    return [s.strip(" .") for s in re.split(r"(?<=[.;!?])\s+|\s*;\s*", text) if s.strip(" .;")]


def tokens(sentence: str) -> list[str]:
    s = re.sub(r"\([^)]*\)", " ", sentence.lower())
    return re.findall(r"[a-z0-9][a-z0-9-]*|[,:%]", re.sub(MEASURED, " ", s))


def is_unit(noun: str) -> bool:
    return noun.split()[-1] in UNITS


def scaled(noun: str) -> str:
    """'irrigation level' becomes 'irrigation', but 'treatment' stays."""
    words = noun.split()
    return " ".join(words[:-1]) if len(words) > 1 and words[-1] in SCALE else noun


# --- finding the pieces -----------------------------------------------------------------


def mentions(t: list[str]) -> list[Mention]:
    """Amounts and determined nouns, from left to right."""
    out, i = [], 0

    def noun(j: int) -> tuple[str, int]:
        words = []
        while (
            j < len(t)
            and len(words) < 3
            and t[j] not in STOP
            and t[j].isalpha() | ("-" in t[j]) | (t[j] == "co2")
        ):
            if value(t[j]) is not None:
                break
            words.append(t[j])
            j += 1
            if singular(words[-1]) in UNITS and (j == len(t) or singular(t[j]) not in UNITS):
                break  # "each participant tastes": the noun ends here
        return (singular(" ".join(words)) if words else ""), j

    while i < len(t):
        n = value(t[i])
        if n is not None and i + 2 < len(t) and singular(t[i + 1]) in SCALE and t[i + 2] == "of":
            word, j = noun(i + 3)  # three levels of drought
            if word:
                out.append(Mention("choice", word, n, i, j))
                i = j
                continue
        if t[i] == "each" and out and i + 1 < len(t) and t[i + 1] in GIVE:  # 5 rooms, each set to
            out.append(Mention("each", out[-1].noun, 0, i, i + 1))
            i += 1
            continue
        if t[i] in ("a", "an") and i and t[i - 1] in PLACE:  # 4 plots of a strip
            word, j = noun(i + 1)
            if word and is_unit(word):
                out.append(Mention("each", word, 0, i, j))
                i = j
                continue
        if t[i] == "one" and i + 2 < len(t) and t[i + 1] == "of" and value(t[i + 2]) is not None:
            word, j = noun(i + 3)
            if word:
                out.append(Mention("choice", word, value(t[i + 2]), i, j))
                i = j
                continue
        if t[i] in ("each", "every", "per", "whole", "entire", "single", "individual"):
            j = i + 1
            while j < len(t) and t[j] in (
                "each",
                "every",
                "of",
                "the",
                "whole",
                "entire",
                "single",
                "individual",
                "a",
                "one",
            ):
                j += 1
            total = value(t[j]) if j < len(t) else None
            word, k = noun(j + (total is not None))
            if word:
                out.append(Mention("each", word, total or 0, i, k))
                i = k
                continue
        if n is not None and t[i] != "one":
            word, j = noun(i + 1)
            if word:
                out.append(Mention("amount", word, n, i, j))
                i = j
                continue
        if t[i] not in STOP and t[i].isalpha():
            word, j = noun(i)
            if word:
                out.append(Mention("bare", word, 0, i, j))
                i = j
                continue
        i += 1
    return out


def known(noun: str, table) -> str | None:
    """The name in `table` that a noun refers to: 'bench' or 'main plot'."""
    noun = scaled(noun)
    if noun in table:
        return noun
    for name in table:
        if noun.endswith(" " + name) or name.endswith(" " + noun):
            return name
    return None


# --- reading ----------------------------------------------------------------------------


def read(text: str) -> Protocol:
    """Units, treatments and the unit that receives each treatment."""
    p, totals, used = Protocol(), {}, set()
    parts = sentences(text)
    rest = []
    for i, s in enumerate(parts):
        without = _levels(p, s)  # the sentence without the list of levels
        rest.append(without)
        if without != s:
            used.add(i)
    for i, s in enumerate(rest):
        if _structure(p, s, totals):
            used.add(i)
    for i, s in enumerate(parts):
        if _allocation(p, s):
            used.add(i)
        elif re.search(r"\b(?:gets?|receives?|received|same)\b", s.lower()):
            used.discard(i)  # something is given to something, but it was not understood
    for i, s in enumerate(parts):
        if i not in used and not _remark(p, s):
            p.unread.append(s)
    _resolve(p, totals)
    lowest = [u for u in chain(p) if not p.units[u].sample]
    if {"row", "column"} <= set(p.units) and not lowest:
        lowest = ["row:column"]
    for t in p.treatments.values():
        if t.unit is None and lowest:
            t.unit = lowest[0]
            p.assumed.append(f"{t.name} is assigned to single {plural(lowest[0])}")
    roots = [n for n, u in p.units.items() if u.within is None and n not in ("row", "column")]
    if len(roots) > 1:
        p.warnings.append(
            f"it is not said how {', '.join(plural(r) for r in roots)} lie in each other"
        )
    loose = set()
    for t in map(tokens, parts):
        for m in mentions(t):  # a plural such as "calves are kept in pairs"
            if m.kind == "bare" and is_unit(m.noun) and singular(t[m.end - 1]) != t[m.end - 1]:
                loose.add(m.noun)
    for noun in sorted(loose):
        if not known(noun, p.units) and not known(noun, p.treatments):
            p.warnings.append(f"{plural(noun)} are mentioned, but not how many there are")
    for name in p.units:
        if not is_unit(name):
            p.assumed.append(f"'{name}' is a kind of unit, not a treatment")
    return p


def chain(p: Protocol) -> list[str]:
    """Nested units from the smallest to the largest, without rows and columns."""
    inside = {u.within for u in p.units.values()}
    ends = [n for n in p.units if n not in inside and n not in ("row", "column")]
    out = []
    if ends:
        name = max(ends, key=lambda n: len(_above(p, n)))
        out = [name, *_above(p, name)]
    elif p.units.get("row") and p.units["row"].within:
        name = p.units["row"].within
        out = [name, *_above(p, name)]
    return out


def _above(p: Protocol, name: str) -> list[str]:
    out = []
    while (name := p.units[name].within) and name not in out:
        out.append(name)
    return out


def _values(text: str) -> list[str]:
    parts = re.split(r"\s*[,/]\s*(?:and |or )?|\s+(?:and|or|versus|vs\.?)\s+", text.strip(" ."))
    parts = [p.strip() for p in parts if p.strip()]
    if len(parts) > 1 and (m := re.fullmatch(r"(-?[\d.]+)\s*(\D.*)", parts[-1])):
        if all(re.fullmatch(r"-?[\d.]+", p) for p in parts[:-1]):  # 0, 50 and 100 kg
            parts = [f"{q} {m[2]}" for q in [*parts[:-1], m[1]]]
    return parts


def _levels(p: Protocol, sentence: str) -> str:
    """Treatments whose levels are written out. Returns the sentence without the lists."""
    rest = sentence

    def add(before: str, listed: str, title: bool = False):
        nonlocal rest
        words = re.findall(r"[a-z][a-z0-9-]*", before.lower()) if title else []
        title = 0 < len(words) < 4
        for w in reversed(re.findall(r"[a-z][a-z0-9-]*", before.lower())):
            if title or w in STOP or len(words) == 2:
                break
            words.insert(0, w)
        levels = _values(listed)
        if words and is_unit(words[-1]):  # "heating is switched per bay (18, 22, 26 C)"
            first = mentions(tokens(sentence))[:1]
            words = first[0].noun.split() if first and not is_unit(first[0].noun) else []
        if words and len(levels) > 1:
            name = scaled(singular(" ".join(words)))
            if not is_unit(name):
                p.treatments[name] = Treatment(name, levels)
                rest = rest.replace(listed, " ")

    for m in re.finditer(r"([^().,;:]+)\(([^)]+)\)", sentence):
        if n := re.fullmatch(r"\s*(\S+) levels?\s*", m[2].lower()):  # irrigation (3 levels)
            noun = scaled(singular(re.findall(r"[a-z][a-z0-9-]*", m[1].lower())[-1]))
            if value(n[1]) and not is_unit(noun) and noun not in STOP:
                levels = [f"{noun} {i + 1}" for i in range(value(n[1]))]
                p.treatments.setdefault(noun, Treatment(noun, levels))
            continue
        add(m[1], m[2])
    if m := re.fullmatch(
        r"([^().,;]+?) (?:received?|gets?|is given|are given) either ([a-z -]+?) or ([a-z-]+) ([a-z -]+)",
        sentence,
        re.I,
    ):
        words = scaled(singular(m[4].lower()))
        p.treatments[words] = Treatment(
            words, [m[2], m[3]], known(singular(m[1].lower()), p.units) or singular(m[1].lower())
        )
        return ""
    if (m := re.fullmatch(r"([^:().,]+): ([^()]+,[^()]+)", sentence)) and len(m[1].split()) < 4:
        add(m[1], m[2], title=True)
    elif (m := re.fullmatch(r"([^:()]+): ([^():]+)", sentence)) and (noun := _listed(m[1], m[2])):
        p.treatments[noun] = Treatment(noun, _values(m[2]))
        rest = rest.replace(m[2], " ")
    elif m := re.fullmatch(
        r"([^:().,]+?) (?:is|are|was|were) (?:set|kept|held|fixed) (?:to|at) ([^()]+?)"
        r"(?:,? (?:one|each|with|per|in|on|for)\b.*)?",
        sentence,
    ):
        if all(re.match(r"-?\d", x) for x in _values(m[2])):
            add(m[1], m[2])
    elif m := re.fullmatch(
        r"([^:().,]+?) (?:at|is either|has the levels|with the levels) ([^()]+)", sentence
    ):
        if not GIVE & set(tokens(m[2])):
            add(m[1], m[2])
    return rest


def _listed(before: str, after: str) -> str | None:
    """The treatment in "we compare 3 fertilisers: N, P and K" or "a different dose: 0, 5 or 10 mg"."""
    words = re.findall(r"[a-z0-9][a-z0-9-]*", before.lower())
    noun: list[str] = []
    while words and value(words[-1]) is None and words[-1] not in STOP | {"different", "following"}:
        noun.insert(0, words.pop())
    number, levels = value(words[-1]) if words else None, _values(after)
    if not noun or len(noun) > 3 or len(levels) < 2 or is_unit(singular(noun[-1])):
        return None
    name = singular(" ".join(noun))
    known_word = name.split()[-1] in TREATMENTS | set(SCALE)
    return scaled(name) if number == len(levels) or (number is None and known_word) else None


def _structure(p: Protocol, sentence: str, totals: dict) -> bool:
    t = tokens(sentence)
    ms, words, found = mentions(t), set(t), False
    testing, sampling = bool(words & TEST), bool(words & MEASURE)

    def treatment(m: Mention) -> bool:
        noun = scaled(m.noun)
        if known(noun, p.treatments):
            return True
        if known(noun, p.units) or is_unit(m.noun):
            return False
        last = noun.split()[-1]
        given = m.kind == "amount" and bool(words & (GIVE - NOT_GIVING))
        return last in TREATMENTS or noun != m.noun or testing or given or m.kind == "choice"

    def unit(name: str) -> str:
        name = known(name, p.units) or name
        p.units.setdefault(name, Unit(name))
        return name

    def nest(child: str, count: int, parent: str):
        nonlocal found
        parent, child = unit(parent), unit(child)
        if parent == child or child in _above(p, parent) or parent in ("row", "column"):
            return
        u = p.units[child]
        u.sample = sampling and u.within is None
        u.within, u.count = parent, count or u.count
        found = True

    if {"rows", "columns"} <= words:  # a grid; "each bench has 3 rows and 4 columns"
        n = {m.noun.split()[-1]: m.number for m in ms if m.kind == "amount"}
        place = next((m.noun for m in ms if m.kind == "each"), None)
        if "row" in n and "column" in n:
            parent = unit(place) if place else None
            p.units["row"] = Unit("row", n["row"], parent)
            p.units["column"] = Unit("column", n["column"], parent)
            return True

    for m in ms:
        if m.kind in ("amount", "choice") and m.number > 1 and treatment(m):
            name = scaled(m.noun)
            if not known(name, p.treatments):
                levels = [f"{name} {i + 1}" for i in range(m.number)]
                if re.search(
                    r"\b(?:an?|one|the) (?:untreated |unsprayed )?control\b", sentence.lower()
                ):
                    levels.append("control")
                p.treatments[name] = Treatment(name, levels)
            found = True

    if m := re.search(
        r"\b([a-z]+) (?:are|is) (\S+) (?:per|in each|on each) ([a-z]+)\b", " ".join(t)
    ):
        if (
            value(m[2]) and singular(m[1]) in UNITS and singular(m[3]) in UNITS
        ):  # the plots are 4 per block
            nest(singular(m[1]), value(m[2]), singular(m[3]))
    here = [m for m in ms if m.kind in ("amount", "each") and not treatment(m)]
    for m in here:
        if m.kind == "each" and m.number:  # each of 8 meadows
            totals[unit(m.noun)] = m.number
    for a, b in zip(here, here[1:]):
        gap = [w for w in t[a.end : b.start] if w not in ("the", "a", ",")]
        if b.noun == "group" and a.kind == b.kind == "amount" and {"divided", "split"} & set(gap):
            # "30 mice are divided into 3 groups": the mice are in the groups
            nest(a.noun, 0, b.noun)
            totals[unit(a.noun)], totals[unit(b.noun)] = a.number, b.number
            p.warnings.append(
                f"are the {plural(a.noun)} of a group kept together? If a group is only a name for "
                f"{plural(a.noun)} with the same treatment, leave it out and write: each {a.noun} gets ..."
            )
            continue
        hold, place = bool(HOLD & set(gap)) or gap == ["of"], bool(PLACE & set(gap))
        if a.kind == "each" and b.kind == "amount":
            before = t[a.start - 1] if a.start else ""
            if hold or gap == ["into"] or before in PLACE or not (place or "and" in gap):
                nest(b.noun, b.number, a.noun)
        elif a.kind == "amount" and b.kind == "each" and "and" not in gap:
            nest(a.noun, a.number, b.noun)
        elif a.kind == b.kind == "amount" and "and" not in gap:
            if hold:
                nest(b.noun, b.number, a.noun)
                if p.units[unit(a.noun)].within is None:
                    totals[unit(a.noun)] = a.number
            elif place:
                nest(a.noun, 0, b.noun)
                totals[unit(a.noun)], totals[unit(b.noun)] = a.number, b.number
    for m in here:
        if m.kind == "amount" and (name := unit(m.noun)):
            if p.units[name].within is None and name not in totals:
                totals[name] = m.number
            found = True
    return found


def _allocation(p: Protocol, sentence: str) -> bool:
    """Which unit receives a treatment."""
    t = tokens(sentence)
    ms, words, done = mentions(t), set(t), False
    low = " ".join(t)
    if m := re.search(
        r"\bhalf of the ([a-z ]+?) (?:is|are|gets?|receives?) (?:[a-z]+ with )?(?:an? |the )?([a-z]+)",
        low,
    ):
        u, name = known(singular(m[1]), p.units), singular(m[2])
        if u and name not in STOP:
            p.treatments.setdefault(name, Treatment(name, ["none", name])).unit = u
            return True
    if m := re.search(
        r"\ball ([a-z ]+?) (?:in|on|of|within) (?:a|one|each|the same) ([a-z ]+?)\b.*\bthe same ([a-z ]+)",
        low,
    ):
        u, name = known(singular(m[2]), p.units), known(singular(m[3]), p.treatments)
        if u and name:
            p.treatments[name].unit = u
            return True
    if not words & GIVE and not words & {"gets", "get", "receive", "receives"}:
        return False
    here = [
        (m, known(m.noun, p.units))
        for m in ms
        if m.kind in ("each", "bare") or (m.start and t[m.start - 1] == "the")
    ]
    here = [(m, u) for m, u in here if u and is_unit(u) | (m.kind == "each")]
    for name, treat in p.treatments.items():
        stem = re.escape(name[:-1] if name.endswith("y") else name)
        for m in re.finditer(rf"\b{stem}", low):
            at = len(low[: m.start()].split())
            after = [
                (q, u) for q, u in here
                if q.start > at and (q.kind == "each" or u not in ("block", "replicate", "row", "column"))
                and t[q.start - 1] != "within"
            ]  # fmt: skip
            before = [
                (q, u) for q, u in here
                if q.end <= at and q.kind == "each" and (not q.start or t[q.start - 1] not in PLACE)
            ]  # fmt: skip
            pick = after[:1] or before[-1:]
            if pick:
                treat.unit = pick[0][1]
                done = True
                break
    return done


def _remark(p: Protocol, sentence: str) -> bool:
    """Sentences that carry no structure: aims, responses and repeated measurements."""
    s = sentence.lower()
    if m := re.search(
        r"\b(?:\w+ times|every (?:day|week|month)|weekly|daily|monthly|on \w+ (?:dates|occasions))\b",
        s,
    ):
        p.warnings.append(
            f"repeated measurements ('{m[0]}') are serially correlated, and the compiler treats one value per unit"
        )
        return True
    return bool(
        re.search(
            r"\b(?:aim|goal|purpose|question|hypothes\w+|response|yield|biomass|want to know)\b", s
        )
    ) and not re.search(r"\d", s)


def _resolve(p: Protocol, totals: dict) -> None:
    """Turn totals such as '24 pots on 6 benches' into counts per larger unit."""
    for name in sorted(p.units, key=lambda n: len(_above(p, n))):
        u = p.units[name]
        above = 1
        for up in _above(p, name):
            above *= max(p.units[up].count, 1)
        if u.count == 0 and name in totals:
            if totals[name] % above:
                p.warnings.append(
                    f"{totals[name]} {name}s cannot be shared equally by {above} {u.within}s"
                )
            u.count = max(1, totals[name] // above)
        elif u.count == 0:
            u.count = 1
            p.assumed.append(f"there is one {name}, because the text gives no number")
