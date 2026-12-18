# The search loop

The loop is in `src/bespoke_schema/search.py`. Try it with:

```sh
uv run bespoke-schema search workloads/tpch/example_search/*.toml
```

Each file is one round's proposal.

## Before the first round

The original design is measured. It is the starting point of the curve, and it does not count against
the budget because it is the same for every proposer.

## Each round

1. **Propose.** The proposer sees everything learned so far and returns a proposal, or nothing if it has
   no more ideas.
2. **Validate.** Problems are recorded for the proposer to see, and the search moves to the next round.
3. **Evaluate.** New structures and options join the pool. Later proposals can build on them.
4. **Solve.** The predicted curve is recalculated from the whole pool.
5. **Verify.** Up to three new designs are built and measured in full, starting with those expected to
   raise the score most. A design is verified only once, and expected gains small enough to be timing
   noise are skipped.

If a proposal contains complete designs, as the language model's does, steps 3 and 4 are skipped and
every design is verified.

Timings drift over hours, so the original design is measured again whenever new designs are verified.
Each design is compared with the original as it performed at that moment.

## When it stops

- The budget runs out.
- The round limit is reached. This also stops a proposer that only sends invalid proposals.
- The proposer has no more ideas.

## The budget

The budget is **database time**: building, checking and measuring, both for proposals and for verifying
designs. Time the language model spends on questions counts too. Two details matter for fair comparisons:

- It is checked between rounds, so the last round can run over. `progress.csv` records the score against
  time spent, so searches can still be compared at the same budget.
- A cached result is charged what it originally cost. Running second gives no advantage.

The limits are in the `[search]` section of the config file.

## Saved files

Each search gets its own folder in `runs/`, updated after every round:

| File | Contents |
|---|---|
| `run.json` | Settings, server version, and why the search stopped |
| `round_01.json`, ... | The proposal, any problems, and every measurement |
| `progress.csv` | Score and time spent after each round |
| `frontier.csv` | The tradeoff curve so far |
| `transcript.jsonl` | The conversation, for language model runs only |

## Writing a new proposer

A proposer needs one method:

```python
def propose(self, state: SearchState) -> Proposal | None: ...
```

`state.pool` has every measurement, `state.frontier` is the current curve, and `state.rounds[-1]` shows
how the last proposal did. `propose/scripted.py` is the simplest example.
