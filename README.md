![protocol-to-doe-compiler](assets/banner.svg)

[![tests](https://github.com/lunganlungpg/protocol-to-doe-compiler/actions/workflows/tests.yml/badge.svg)](https://github.com/lunganlungpg/protocol-to-doe-compiler/actions/workflows/tests.yml)

Write a trial protocol in plain English and get back what a statistician would draw first: the units and how they are nested, the Hasse diagram, the skeleton analysis of variance, the mixed model, a randomised layout, and a clear warning if an effect cannot be tested.

**[Paste your protocol in the browser](https://lunganlungpg.github.io/protocol-to-doe-compiler/)** · [Maths and reading rules](docs/methods.md)

> Temperature (18, 26 C) is set per growth chamber. There are 2 growth chambers. Each growth chamber holds 20 pots. We compare 4 varieties. Each pot gets one variety.

![Hasse diagram of the protocol above: temperature has no error term](assets/chambers.svg)

```
error: temperature cannot be tested: it is confounded with growth chambers, and no degrees
of freedom are left between growth chambers. More pots do not help
With 7 of the growth chamber units every effect has at least 5 error degrees of freedom.
```

## Quick start

```bash
git clone https://github.com/lunganlungpg/protocol-to-doe-compiler
cd protocol-to-doe-compiler
pip install -e ".[dev]"
doe-compile examples/protocols/split_plot.txt --out my_trial
```

`my_trial/` then holds `design.csv` with the randomised layout, `hasse.svg`, and `design.doe.toml`, a test specification for [doe-unit-test](https://github.com/lunganlungpg/doe-unit-test). The exit code is 0 for a sound design, 1 for errors and 2 for an unclear text.

```python
import protodoe as P

plan = P.compile_protocol(
    "We compare 4 varieties and 3 irrigation levels. There are 2 greenhouses with 6 benches each. "
    "Each bench holds 4 pots. Irrigation can only be changed for whole benches. "
    "Varieties are randomised to pots within benches."
)
print(plan.report())
print(plan.lme4())  # y ~ irrigation * variety + (1 | greenhouse) + (1 | greenhouse:bench)
P.compile_protocol("We compare 4 varieties in 5 blocks of 4 plots.", strict=True)  # raises Unclear
```

![Hasse diagram of the split plot](assets/split_plot.svg)

## How well does it read?

The reader is a vocabulary of about 150 nouns and a dozen rules. It is **not** a language model. It always prints what it understood, and it lists every sentence it did not understand and every assumption.

| Protocols | Number | Right | Asks a question | Silently wrong |
| --- | ---: | ---: | ---: | ---: |
| used to write the rules | 48 | 42 | 6 | 0 |
| written after the reading rules were finished | 12 | 7 | 5 | 0 |

- **On new texts it was right 7 times out of 12.** Expect to rephrase. Short sentences such as "Each bench holds 4 pots" work, long ones from a methods section often do not.
- At first 3 of the 12 were wrong without a question. Two general checks were added after that (units that hang in the air, and units without a number), so the zero in the last row is not an independent result.
- All 60 texts were written for this repository. Real protocols will be harder.

**You can use another reader.** `Protocol.from_dict` takes the units and treatments as data, so a language model or a form can do the reading. The verification does not change and does not depend on the wording:

```python
p = P.Protocol.from_dict({
    "units": [{"name": "bench", "count": 6}, {"name": "pot", "count": 4, "within": "bench"}],
    "treatments": [{"name": "light", "levels": ["low", "high"], "unit": "bench"}],
})
print(P.compile_protocol(p).report())
```

## What the verification finds

| Finding | Meaning |
| --- | --- |
| confounded, no degrees of freedom left | One chamber for each temperature. More pots do not help. |
| cannot be separated from other effects | Light and humidity are both set per room, and there are two rooms. |
| not connected | Some varieties never share a block, directly or through others. |
| information in several strata | Incomplete blocks: a mixed model recovers the rest. |
| few error degrees of freedom | The test exists but is weak. `how_many` gives the number of units you need. |

**The layouts are good, not only valid.** Treatments are exchanged between units until they are spread evenly. The A-efficiency within blocks reaches at least 98.8 % of the theoretical upper bound in the eight cases tried, and the balanced designs for (7, 7, 3), (9, 12, 3), (6, 10, 3) and (13, 13, 4) varieties, blocks and plots per block are found exactly.

```mermaid
flowchart LR
  A[Protocol in English] --> B[Reader]
  B -->|units, treatments| D[Strata and Hasse diagram]
  B -->|not understood, assumed| C[Questions]
  X[Form or language model] -->|from_dict| D
  D --> E[Randomised layout]
  E --> F[Where is each effect estimated?]
  D --> F
  F --> G[Findings]
  F --> H[Model for lme4 and aov]
  E --> I[design.csv and test specification]
```

## Limits

- One chain of nested units, with rows and columns at the bottom if you like. Two crossed structures at once, crossover trials and unequal group sizes are not covered.
- All combinations of the treatments are used. Fractions and added controls in a factorial are not.
- Repeated measurements are noticed but not modelled.
- English only.

## References

- Bailey, R. A. (2008). *Design of Comparative Experiments*. Cambridge University Press.
- Brien, C. J. and Bailey, R. A. (2006). Multiple randomizations. *Journal of the Royal Statistical Society B* 68, 571–609.
- Nelder, J. A. (1965). The analysis of randomized experiments with orthogonal block structure. *Proceedings of the Royal Society A* 283, 147–178.

MIT licence. To cite, see [CITATION.cff](CITATION.cff).
