# Methods

## Reading

1. **Pieces.** The text is split into sentences and words. A *mention* is an amount with a noun ("6 benches"), a determined noun ("each bench", "per bench", "a bench" after a preposition), a choice ("one of 5 isolates") or a bare noun.
2. **Lists of levels.** "nitrogen (0, 50, 100 kg)", "Nitrogen: 0, 50, 100 kg" and "nitrogen at 0, 50 or 100 kg" define treatments.
3. **Unit or treatment?** A noun is a unit if it is in the list of units, and a treatment if it is in the list of treatments, ends in a word such as *level*, *rate* or *dose*, follows a verb such as *compare*, or has a list of levels. A noun outside the vocabulary is reported as an assumption.
4. **Nesting.** Two neighbouring mentions and the words between them decide: "each bench holds 4 pots", "4 pots per bench", "6 benches with 4 pots each", "24 pots on 6 benches" (a total).
5. **Allocation.** In a sentence with a verb of giving, a treatment belongs to the next unit after it ("irrigation is set per bench"), or to the unit that is the subject ("each pot gets one variety").
6. **What is left.** Sentences without any fact, treatments without a unit, units without a number and units that are not connected to the others are returned as questions.

The word lists are in `results/vocabulary.json`. The web page uses the same file and the same rules in JavaScript. Both gave the same units, treatments and questions for all 60 texts of `examples/protocols/corpus.json`.

## Strata

The units form a partially ordered set: each unit lies in one larger unit, and the cells of a grid lie in a row and in a column. Let $P_F$ average the observations within each unit of type $F$. The strata have the projectors

$$Q_F = P_F - \sum_{G \succ F} Q_G ,$$

where $G \succ F$ runs over all types that contain $F$, including the whole experiment. For nested units this is $P_F - P_{\text{parent}}$, for cells $P_{rc} - P_r - P_c + P_{\text{parent}}$. The degrees of freedom follow in the same way from the numbers of units. This is an orthogonal block structure in the sense of Nelder.

## Effects

The treatments are taken in the order of their number of factors: main effects first, then interactions of two and three. $B$ is an orthonormal basis of the part of an effect that is orthogonal to the mean and to all earlier effects. If it has fewer dimensions than $\prod (l_i - 1)$, the effect is partly or fully aliased, and that is an error.

$$E_F = B^\top Q_F B, \qquad \sum_F E_F = I .$$

The eigenvalues of $E_F$ are the canonical efficiency factors in stratum $F$. Their mean is the share of information that the reports show. An eigenvalue of zero in the main stratum means that some comparison cannot be made there at all.

**Error degrees of freedom.** Let $B_\bullet$ hold the bases of all effects. Stratum $F$ keeps

$$\nu_F = d_F - \operatorname{rank}(Q_F B_\bullet)$$

degrees of freedom for error. If an effect has its information in a stratum with $\nu_F = 0$, there is nothing to compare it with. This is the formal version of pseudoreplication.

## Layout

Treatments with the same unit form a factorial with $k$ combinations. They are first placed in turn. For all larger units and for the treatments already placed on them, $N$ counts how often each combination occurs. Random pairs of units exchange their combinations whenever this lowers

$$\sum_{\text{groupings}} \left\Vert N^\top N \right\Vert^2 ,$$

the sum of squared concurrences. This is the second step of an (M, S)-optimal search and leads to balanced designs where they exist and are easy to find. Grids start from a cyclic square. Afterwards the labels of the combinations are permuted, and whole units are permuted inside their larger units, or rows and columns inside their grid. This is the randomisation that belongs to the block structure.

**Upper bound.** For $v$ varieties in blocks of $k < v$ plots the A-efficiency within blocks is at most $v(k-1)/(k(v-1))$, with equality for balanced designs. `results/layouts.csv` compares.

## Checks

- Strata, degrees of freedom and error terms of a split plot.
- For all protocols: the degrees of freedom add up to $n-1$ and the information of every effect to 1.
- The parts of a vector in the strata of a grid are orthogonal and add up.
- The balanced design (7, 7, 3) and a 6 × 6 Latin square are found.
- One chamber for each temperature is an error, and seven chambers give five degrees of freedom.
- The reader is right or asks a question for all 60 texts, and the counts of the README are fixed in a test.
