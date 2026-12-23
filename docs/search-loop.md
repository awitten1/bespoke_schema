# The search loop

The loop is in `src/bespoke_schema/search.py`. The `interrogate` command runs it with the language
model as the proposer.

## Before the first round

The original design is measured once and cached. It is the starting point of the curve, and it does
not count against the budget because it is the same for every proposer.

## Each round

1. **Propose.** The proposer returns a proposal with complete designs, or nothing if it has no more
   ideas.
2. **Validate.** Problems are recorded, nothing is built, and the search moves to the next round.
3. **Verify.** Every design in the proposal is built and measured in full. A design is verified only
   once.

The language model proposes once, so its runs have one round.

Timings drift over hours, so the original design is measured again whenever new designs are verified.
Each design is compared with the original as it performed at that moment.

## When it stops

- The budget runs out.
- The round limit is reached. This also stops a proposer that only sends invalid proposals.
- The proposer has no more ideas.

## The budget

The budget is **database time**: building, checking and measuring designs, plus the time the language
model spends on questions and practice runs. Two details matter for fair comparisons:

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
| `transcript.jsonl` | The conversation with the language model |

## Writing a new proposer

A proposer needs one method:

```python
def propose(self, state: SearchState) -> Proposal | None: ...
```

`state.pool` has the original tables, sizes and query times, `state.frontier` is the current curve, and
`state.rounds[-1]` shows how the last proposal did. The proposal must contain complete designs.
`propose/llm/proposer.py` is the only proposer today.
