# How the language model works

The model acts like a consultant. It studies the database by asking questions, then submits one
complete design for one storage limit. It never sees how fast its design is. The code is in
`src/bespoke_schema/propose/llm/`.

```sh
uv run bespoke-schema interrogate                       # the limit in the config, up to 100 questions
uv run bespoke-schema interrogate --storage-limit 2     # twice the size of the base tables
uv run bespoke-schema interrogate --questions 0         # no access to the database
uv run bespoke-schema interrogate --model claude-haiku-5-5 --effort high
```

Each run is a separate conversation with its own budget. A tradeoff curve takes one run per limit,
for example 1.05x, 1.25x, 1.5x, 2x and 3x.

**This command calls the Claude API and costs money.** It needs an Anthropic API key or sign-in.

## Why ask instead of measure?

Asking how many distinct values a column has is cheap. Building a new copy of a large table is not.
Here, full-size structures are built only once, after the model has finished.

Comparing different question limits shows how much knowing the data helps. With `--questions 0` the
model sees only the table definitions and queries.

## What the model can do

| Tool | What it does | Counts as a question? |
|---|---|---|
| `run_query` | Runs a read-only statement and shows the result and what it cost to run | Yes |
| `practice_run` | Tries out ideas on a small sample of the data | Yes |
| `submit_design` | Finishes. A malformed submission comes back with reasons and can be fixed | No |

## What it can ask about

| Topic | How |
|---|---|
| The data | Any `SELECT`, including `estimateCompressionRatio` to compare codecs |
| The workload | `query_history`, a table of made-up past runs with their parameter values |
| Storage | System tables with the sizes of tables, columns and parts |
| The server | The other `system` tables, including logs of its own queries and practice runs |
| Query plans | `EXPLAIN`, including `EXPLAIN ANALYZE`, which runs the query and times each step |
| Skip indexes | `CREATE HYPOTHETICAL INDEX` and `EXPLAIN WHATIF`, which estimate how much an index would skip without building it |
| ClickHouse itself | `system.documentation`, and lists of codecs, index types and table settings |

`query_history` is drawn from the same distributions as the real parameter values, but separately from
the other splits. It shows the range of values each parameter takes without showing which ones will
be timed or checked.

Queries use the same number of threads as real measurements. The model can time queries on the base
tables, but it has no way to time its own structures at full size.

### Logs

ClickHouse's logs, such as `query_log` and `part_log`, are useful but record everything we do. They would
reveal the designs from earlier runs and how fast they were. So our code **wipes them just before the
model's first question**. After that they contain only the model's own queries and its practice runs.

`system.errors` cannot be wiped and keeps old messages, so it is hidden. An integration test searches every
system table for traces of earlier work after a wipe.

## What it submits

The storage limit is in the config (`storage_limit`), relative to the size of the base tables, and
`--storage-limit` overrides it. The model is told to make the workload as fast as it can within the
limit, and that unused storage earns nothing.

A submission is one design: the structures to build and at most one rewritten query per template.
Everything submitted is built. Other templates keep their original query.

The model can reshape a structure to fit the limit, for example by leaving out columns or summarizing
more coarsely.

The design is built, checked and measured exactly as submitted.

- The model is told that a design over the limit fails. The report marks it as exceeded, but it is
  still measured and appears on the curve at its real size.
- A design with a wrong answer, or one that cannot be built, is left off the curve.

## Practice runs

The `practice` database is a small sample of the source. It keeps matching rows, so an order and its
line items are kept or dropped together, and joins still work. A practice run goes through the normal
evaluation steps there and reports:

- **Mistakes and wrong answers**, while they can still be fixed.
- **Estimated size at full scale:** the size on the sample, multiplied by how many more rows the structure
  has on the full data. The rows are counted with a query, so nothing large is built.
- **Whether the structures fit the limit together**, using those estimates.

It does not report speed, because timings on a small sample can mislead. The model can still
find those timings in the logs, along with details such as which projections were used.

In a test with 2% of the data, estimates for structures over 100 KB were within about 13% of the real
size. Estimates for tiny structures can be several times too high, which barely affects total storage.

## What the model is told

All the wording is in `prompts.py`, which contains only text:

- The system prompt has the fixed instructions: the goal, the kinds of structure, and the rules.
- The opening message has table definitions, queries and example parameter values.
  `opening_message.py` fills these in.
- The rest describes the tools and covers situations such as running out of questions.

The examples come from the **practice** split, which practice runs also use to check answers, so the
model can see those values. The train, check and test values stay hidden. In particular the model
never sees the values that are timed, because it could store the answers for exactly those. Comments
in our query files are removed, because they give hints.

The prompt also forbids storing answers for only some parameter values with a slower path for the
rest. A workload has to back that up by drawing its timed values from a wide range, as
[`workloads/tpch22`](workloads.md) does. Otherwise such a design is correct, passes every check, and
scores well.

## Limits

These are in the `[llm]` section of the config file.

| Limit | What happens when it is reached |
|---|---|
| Questions, or database time for questions | The model is told to submit |
| 80% of the spending limit | The model is told to submit |
| The spending limit | The run stops. It is checked before each reply, so one reply can run over |

Database time spent on questions also counts against the search budget.

## Saved files

`transcript.jsonl` in the run's folder has the whole conversation, including summaries of the model's
reasoning. `run.json` has the number of questions, the cost and how the conversation ended.

The transcript is hard to read as it is. This writes it as `transcript.md` next to it, with the
model's thinking, each query and each result in order:

```sh
python3 scripts/read_transcript.py runs/<run>
```

The thinking is a summary that the API writes. The model's raw reasoning is never returned.
