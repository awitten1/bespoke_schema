# Evaluating a proposal

This turns an idea into a size and a set of query times. The code is in
`src/bespoke_schema/evaluate/`. It is used twice:

- A **practice run** tries the model's ideas on a small sample, one group of structures at a time.
- **Verification** builds a submitted design in full, with all its structures together.

Both validate, build, check and measure in the same way. Only practice runs use the plan step.

## 1. Validate

Simple mistakes are caught before any SQL runs: invalid or repeated names, unknown tables or
parameters, or new tables that no query reads. Messages say how to fix the problem,
because a language model will read them. If there is any problem, nothing in the proposal is evaluated.

## 2. Plan

The model lists its rewritten queries, but some structures can help queries that nobody rewrote.
For a practice run, the planner adds these automatically:

- For a projection or index on a base table: the original query of every template that reads that
  table.
- For a projection or index on a new table: every known query that reads that table.

Options that need the same structures are then grouped to share one build.

## 3. Build

Each group is built in a separate `scratch` database, which is emptied before and after. Building one
group at a time isolates the measurements and limits disk use. The original tables are never changed.

A structure's size is the number of bytes it adds on disk. Projections and indexes on an original table
are added to a copy that shares its files, so the copy itself takes almost no time or space.

## 4. Check

A fast wrong answer is worthless. Every query must return the same rows, in the same order, as the
original query. This is tested with random parameter values and with edge cases, such as a range that
matches nothing. It also catches new tables that lost rows or precision the query needs.

One mismatch rejects the query and records why. Passing is strong evidence, but not proof,
that two queries are equivalent.

The original query on the original tables is the answer key, so it is never checked against itself.

## 5. Measure

For each parameter setting, the query runs once to warm up and then five more times. We take the median
of the five, then average over the parameter settings. The number of threads is fixed, and ClickHouse's
caches of earlier results are turned off. Data is already in memory, so these are *warm* timings.

Time is measured by the server, so it leaves out network delays.

## Cached results

Results are saved in `data/evaluation_cache`, so repeating an experiment is quick. The cache is keyed by
everything that affects a result, including the SQL, parameter values, data size and server version.
Delete the folder to measure everything again.

## Safety

Generated SQL runs as a restricted database user called `builder`. It can read the original tables but
only write to `scratch`, and it has no access to files, URLs or other servers. A second user,
`explorer`, runs the language model's questions. It can only read, with
limits on time and memory. Both are defined in `src/bespoke_schema/engine/users.sql`.
