import json
import tomllib
from pathlib import Path

import numpy as np
import pytest

import protodoe as P

CORPUS = json.loads(
    (Path(__file__).parents[1] / "examples" / "protocols" / "corpus.json").read_text()
)
SPLIT = (
    "We compare 4 varieties and 3 irrigation levels. There are 2 greenhouses with 6 benches each. "
    "Each bench holds 4 pots. Irrigation can only be changed for whole benches. "
    "Varieties are randomised to pots within benches."
)


def last(name):
    return name and ":".join(x.split()[-1] for x in name.split(":"))


def matches(text, units, treatments):
    p = P.read(text)
    u = {last(n): [x.count, last(x.within)] for n, x in p.units.items()}
    t = {last(n): [len(x.levels), last(x.unit)] for n, x in p.treatments.items()}
    want = lambda d: {last(k): [a, last(b)] for k, (a, b) in d.items()}  # noqa: E731
    return u == want(units) and t == want(treatments), p


def test_reader_is_right_or_asks():
    right = {"tuned": 0, "last": 0}
    for name, items in CORPUS.items():
        for c in items:
            ok, p = matches(c["text"], c["units"], c["treatments"])
            right[name] += ok
            assert ok or p.questions, c["text"]  # never wrong without a question
    assert right == {"tuned": 42, "last": 7}  # change this only together with the README


def test_split_plot_strata():
    plan = P.compile_protocol(SPLIT)
    assert {f.name: (f.count, f.df) for f in plan.strata} == {
        "greenhouse": (2, 1), "bench": (12, 10), "pot": (48, 36)}  # fmt: skip
    home = {s.term: (plan.home(s), s.df, s.error_df[plan.home(s)]) for s in plan.sources}
    assert home == {
        "variety": ("pot", 3, 27),
        "irrigation": ("bench", 2, 8),
        "variety:irrigation": ("pot", 6, 27),
    }
    assert plan.ok
    assert plan.lme4() == "y ~ irrigation * variety + (1 | greenhouse) + (1 | greenhouse:bench)"
    assert plan.aov() == "aov(y ~ irrigation * variety + Error(greenhouse/bench))"


def test_degrees_of_freedom_and_information_add_up():
    texts = [c["text"] for c in CORPUS["tuned"]]
    for text in texts:
        try:
            plan = P.compile_protocol(text)
        except ValueError:
            continue
        n = len(plan.strata[-1].index)
        assert sum(f.df for f in plan.strata) == n - 1
        for s in plan.sources:
            if s.df:
                assert sum(s.efficiency.values()) == pytest.approx(1, abs=1e-8)
        used = sum(s.df for s in plan.sources)
        assert sum(plan.residual_df.values()) <= n - 1 - used


def test_sweep_parts_are_orthogonal():
    p = P.read(
        "There are 2 rooms. In each room there are 3 rows and 4 columns. We compare 4 lines."
    )
    s = P.strata(p)
    assert [f.df for f in s] == [1, 4, 6, 12]
    y = np.random.default_rng(0).normal(size=(24, 1))
    from protodoe.structure import sweep

    parts = list(sweep(s, y).values())
    np.testing.assert_allclose(sum(parts), y - y.mean(), atol=1e-12)
    for i, a in enumerate(parts):
        for b in parts[:i]:
            assert abs(float((a * b).sum())) < 1e-10


def test_layout_respects_the_protocol():
    for seed in range(5):
        t = P.compile_protocol(SPLIT, seed=seed).table()
        place = list(zip(t["greenhouse"], t["bench"]))
        for b in set(place):
            at = [i for i, x in enumerate(place) if x == b]
            assert len({t["irrigation"][i] for i in at}) == 1
            assert len({t["variety"][i] for i in at}) == 4
        for g in (1, 2):  # irrigation is balanced within greenhouses
            rows = [t["irrigation"][i] for i, x in enumerate(t["greenhouse"]) if x == g]
            assert {rows.count(k) for k in rows} == {8}


def test_known_designs_are_found():
    plan = P.compile_protocol("We compare 7 varieties in 7 blocks of 3 plots.")
    v = plan.sources[0]
    assert v.efficiency["plot"] == pytest.approx(7 / 9)  # the (7, 3, 1) block design
    square = P.compile_protocol("The field has 6 rows and 6 columns. We compare 6 varieties.")
    assert square.sources[0].efficiency == {"row:column": pytest.approx(1)}
    assert square.residual_df == {"row": 5, "column": 5, "row:column": 20}


def test_pseudoreplication_is_an_error():
    text = "Temperature (18, 26 C) is set per growth chamber. There are 2 growth chambers. Each growth chamber holds 20 pots."
    plan = P.compile_protocol(text)
    assert not plan.ok
    assert "confounded with growth chambers" in plan.findings[0].text
    assert P.how_many(text) == ("growth chamber", 7)
    ok = P.compile_protocol(text.replace("are 2 growth", "are 7 growth"))
    assert ok.ok and ok.sources[0].error_df["growth chamber"] == 5


def test_two_factors_on_too_few_units_are_aliased():
    text = (
        "There are 2 rooms with 8 pots each. Light (low, high) is set per room. "
        "Humidity (dry, wet) is controlled per room."
    )
    plan = P.compile_protocol(text)
    errors = " ".join(f.text for f in plan.findings if f.severity == "error")
    assert "humidity cannot be separated" in errors and "2 rooms are too few" in errors


def test_strict_mode_and_empty_texts():
    P.compile_protocol(SPLIT, strict=True)
    with pytest.raises(P.Unclear, match="assumed"):
        P.compile_protocol("We compare 4 varieties in 5 blocks of 4 plots.", strict=True)
    with pytest.raises(P.Unclear, match="no units"):
        P.compile_protocol("We love plants.")


def test_structured_input_for_other_readers():
    d = {
        "units": [{"name": "bench", "count": 6}, {"name": "pot", "count": 4, "within": "bench"}],
        "treatments": [{"name": "light", "levels": ["low", "high"], "unit": "bench"}],
    }
    plan = P.compile_protocol(P.Protocol.from_dict(d))
    assert plan.sources[0].error_df == {"bench": 4}
    d["treatments"][0]["unit"] = "shelf"
    with pytest.raises(ValueError, match="shelf"):
        P.Protocol.from_dict(d)


def test_outputs(tmp_path, capsys):
    f = tmp_path / "protocol.txt"
    f.write_text(SPLIT)
    assert P.main([str(f), "--out", str(tmp_path)]) == 0
    assert "skeleton" in capsys.readouterr().out.lower()
    spec = tomllib.loads((tmp_path / "design.doe.toml").read_text())
    header = (tmp_path / "design.csv").read_text().splitlines()[0].split(",")
    assert spec["random"] == ["greenhouse", "greenhouse:bench"]
    assert set(spec["factors"]) == set(header)
    svg = (tmp_path / "hasse.svg").read_text()
    assert "irrigation" in svg and "2 df, error 8" in svg
    f.write_text("Temperature (18, 26 C) is set per oven. There are 2 ovens with 5 trays each.")
    assert P.main([str(f)]) == 1
    f.write_text("Hello there.")
    assert P.main([str(f)]) == 2


@pytest.mark.parametrize(
    "text,units,treatments",
    [
        (  # was read as a treatment "c" with 30 levels
            "We use 3 growth chambers. Temperature is set to 20, 25 or 30 °C, one per chamber. "
            "Each chamber holds 10 trays with 5 seedlings each.",
            {"growth chamber": (3, None), "tray": (10, "growth chamber"), "seedling": (5, "tray")},
            {"temperature": (["20 °C", "25 °C", "30 °C"], "growth chamber")},
        ),
        (  # was read as 200 plants, and the names of the fertilisers were lost
            "We have 1,200 plants in 12 plots. We compare 3 fertilisers: N, P and K. "
            "Each plot receives one fertiliser.",
            {"plot": (12, None), "plant": (100, "plot")},
            {"fertiliser": (["N", "P", "K"], "plot")},
        ),
        (
            "Four blocks are divided into 3 main plots, and each main plot into 4 subplots. "
            "Irrigation (3 levels) is applied to main plots. Four varieties are sown in subplots.",
            {"block": (4, None), "main plot": (3, "block"), "subplot": (4, "main plot")},
            {
                "irrigation": ([f"irrigation {i}" for i in (1, 2, 3)], "main plot"),
                "variety": ([f"variety {i}" for i in (1, 2, 3, 4)], "subplot"),
            },
        ),
    ],
)
def test_measurements_lists_and_large_numbers(text, units, treatments):
    p = P.read(text)
    assert {n: (u.count, u.within) for n, u in p.units.items()} == units
    assert {n: (t.levels, t.unit) for n, t in p.treatments.items()} == treatments
    assert not p.questions


def test_groups_of_animals_raise_a_question():
    p = P.read(
        "30 mice are divided into 3 groups of 10. Each group gets a different dose: 0, 5 or 10 mg."
    )
    assert (p.units["mouse"].count, p.units["mouse"].within) == (10, "group")
    assert p.treatments["dose"].levels == ["0 mg", "5 mg", "10 mg"]
    assert any("kept together" in q for q in p.questions)


def test_measurements_are_not_amounts():
    p = P.read("There are 4 blocks with 6 plots of 10 m2 each. We compare 6 varieties at 80 kg/ha.")
    assert {n: u.count for n, u in p.units.items()} == {"block": 4, "plot": 6}
    assert list(p.treatments) == ["variety"]
