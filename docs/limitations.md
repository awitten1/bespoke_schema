# Limitations

## Not built yet

- The **rules baseline**.
- **Good results from a real language model.** One real run has been done, with earlier instructions.
  The model asked 2 questions and proposed 1 structure.
- **Feedback for the language model.** It makes one submission and does not learn from measurements.
- **Final results on the test split.** Curves currently come from the train split.
- A **new benchmark** that language models have not seen.

## Deliberate simplifications

- **Base tables never change.** Better compression or sort orders for the base tables themselves are out
  of scope, even where they would save both space and time.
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
  drifted by more between sessions. Two runs of the same scripted search scored
  about 1.4% apart. Run
  `bespoke-schema noise` to check your machine, and repeat searches before trusting small differences.
- **The best design found is not always the best possible.** The solver is exact, but only for the ideas
  it was given.

## Gaps to be aware of

- **Only one command can run at a time**, because all of them use the same `scratch` database.
- **An interrupted search cannot be resumed**, although its finished rounds are saved and cached.
- **Large data needs more work.** Data is generated in one step and each table is loaded as one file,
  which may not fit in memory at large scale factors.
