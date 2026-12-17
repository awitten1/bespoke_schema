# Limitations

## Not built yet

- The **rules baseline** and the **language model proposer**. Nothing calls a language model today.
- **Final results on the test split.** Curves currently come from the train split.
- A **new benchmark** that language models have not seen.

## Deliberate simplifications

- **The data never changes.** The cost of keeping views, projections and indexes up to date is ignored.
  Build time counts against the search budget, but not against a design.
- **Queries run one at a time**, with data already in memory. Results may differ under heavy load or when
  reading from disk.
- **Server settings are fixed.** Only the physical design changes.

## Approximations

- **Matching answers are not proof.** A wrong rewrite could pass if none of the tested values exposes it.
- **Predictions ignore interactions** between structures. Verification corrects this, but only for the
  designs that are verified. A good design with a poor prediction can be missed.
- **Timings are noisy.** Repeated measurements on the development laptop varied by about 2%, and they
  drifted by more between sessions. The same scripted search scored 2.567 and 2.531 in two runs. Run
  `bespoke-schema noise` to check your machine, and repeat searches before trusting small differences.
- **The best design found is not always the best possible.** The solver is exact, but only for the ideas
  it was given.

## Gaps to be aware of

- **Smaller but slower designs are not pursued**, because they add nothing to the score. Someone willing
  to give up speed for less storage will not see those options.
- **Only one command can run at a time**, because all of them use the same `scratch` database.
- **An interrupted search cannot be resumed**, although its finished rounds are saved and cached.
- **Large data needs more work.** Data is generated in one step and each table is loaded as one file,
  which may not fit in memory at large scale factors.
