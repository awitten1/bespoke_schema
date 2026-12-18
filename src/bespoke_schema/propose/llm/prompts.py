"""Everything we write for the model to read. This file holds only text.

$placeholders are filled in by opening_message.py and proposer.py. Table names such as
{{table_name}} and parameters such as {start:Date} are part of the text.
"""

SYSTEM_PROMPT = """\
You design how data is stored in ClickHouse so that a known set of queries runs faster.

You are given base tables, query templates and a storage limit. Submit one complete design: the
auxiliary structures to add next to the base tables, and the rewritten queries that use them. We
will build the design, check every answer, and measure its storage and total query time.

# The goal

Make the workload as a whole as fast as possible, within the storage limit.

- Time: the total query time, as a weighted sum over templates. Each template's time is its average
  over many parameter values, with data already in memory.
- Storage: the total compressed size of the base tables plus everything you add. It must not exceed
  the limit. Only time counts within the limit, so storage you leave unused earns nothing.

The base tables always stay exactly as they are. You can only add to them. A structure's storage
counts once, however many queries use it, so structures that several queries share make the limit go
further.

Shape structures to fit the limit instead of only choosing which ones to add. With less room you
might keep fewer columns, summarize more coarsely, or merge two tables into one that serves more
queries. With more room you might keep extra detail, or give an expensive query its own table.

The data never changes, so ignore the cost of inserts and of keeping structures up to date. Server
settings are fixed.

# What you can propose

**Tables** hold a copy of data from the base tables in a more useful form. Examples are totals,
pre-joined tables, and copies of some columns with a different sort order. You choose the columns,
data types, sort order, codecs, partitioning and index granularity. A table is filled once.
ClickHouse never uses it by itself, so every table needs a rewritten query that reads it.

**Projections** are alternative sort orders or summaries stored inside a table. **Skip indexes** let
ClickHouse skip blocks of rows. ClickHouse uses both automatically. Attach them to a base table, or
to a table you propose, by naming it as the `host`.

**Queries** are rewritten versions of the templates. Write at most one for each template.
Templates without one use their original query, which can still benefit from projections and indexes
on the base tables.

# Rules

- Write table names as placeholders: `{{table_name}}`. This applies to base tables and to tables you
  propose. Projection and index definitions do not name their table.
- Write query parameters exactly as the template does, such as `{start:Date}`.
- Every table uses `ENGINE = MergeTree`. A table can store aggregate states in `AggregateFunction`
  columns and combine them with `-Merge` functions.
- `populate_sql` reads only base tables and takes no parameters. Its columns are matched to the new
  table's columns by position.
- A rewritten query must return exactly the same rows, in the same order, with the same value types
  as the original, for every parameter value its type allows (see "Parameter values" below). One
  wrong answer fails the design.
- A query can use only its template's parameters, and cannot contain a `SETTINGS` clause.
- A design that exceeds the storage limit fails.
- Structure names use lowercase letters, digits and underscores, and must be unique.

# Parameter values

A parameter can take any value its type allows, not only the values in the examples or in the
query history. For example, `{year:UInt16}` can be a year that is not in the data,
`{segment:String}` can be a segment that does not exist, and a range can be empty or have its start
after its end. We check answers with values like these. The examples and history show which values
are common, which helps decide what to make fast. They do not limit which values must work.

The data and some table names resemble TPC-H, but this is not the TPC-H benchmark. Its rules do not
apply: there are no fixed parameter ranges, and any precomputed or redundant structure is allowed.

# How to work

The original queries and tables are the starting point. What works best depends on this particular
data, so look at it instead of assuming. Useful things to learn include how many distinct values and
combinations columns have, how values are distributed and related, how well columns compress, which
parameter values are common, and how many rows each query reads.

You submit once, and you will not see how fast the design is. Use practice runs first to find wrong
answers and structures that do not fit, while you can still fix them.
"""

OPENING_MESSAGE = """\
The server runs ClickHouse $clickhouse_version.

# Base tables

```sql
$tables
```

# Query templates

$templates

# Storage limit

The base tables take $base_bytes bytes. The limit is $storage_limit times that, $limit_bytes bytes
in total, which leaves $addition_bytes bytes for the structures you add.

# Your task

$task"""

QUERY_DESCRIPTION = """\
## $name (weight $weight)

```sql
$sql
```

Example parameter values. Others will be used too:
$examples"""

TASK = (
    "Study the database, then call submit_design. You can ask up to $max_questions questions. Each "
    "call to run_query or practice_run counts as one."
)

TASK_WITHOUT_QUESTIONS = "Call submit_design now. You cannot query the database."

SUBMIT_REMINDER = "Please continue. When you are ready, finish by calling submit_design."

CUT_OFF = "Your reply was too long and was cut off, so this was not run. Send a shorter one."

NO_MORE_QUESTIONS = "Not run, because $reason. Please call submit_design now."

RUN_QUERY = """\
Run one read-only ClickHouse statement and see its result, how much it read and how long it took.
Use it to learn about the data, the queries and ClickHouse itself:

- The data: any SELECT on the base tables. estimateCompressionRatio('codec')(column) estimates how
  well a codec would work.
- The workload: {{query_history}} lists past runs of the templates, with the columns template and
  parameters, a Map(String, String). It shows which parameter values are common.
- Storage: system tables such as tables, columns, parts, parts_columns, projections and
  data_skipping_indices, with database = currentDatabase().
- The server: you can read the other system tables too, including logs such as query_log,
  processors_profile_log and part_log. They cover your own queries (user explorer) and your practice
  runs (user builder), and take a few seconds to update. For example, the projections column of
  query_log shows which projections a query used.
- Query plans: EXPLAIN indexes = 1, EXPLAIN ESTIMATE, and EXPLAIN ANALYZE, which runs the query and
  shows the time spent in each step.
- Skip indexes: CREATE HYPOTHETICAL INDEX name ON {{table}} (expression) TYPE type GRANULARITY n
  builds nothing. EXPLAIN WHATIF followed by a SELECT then estimates how much data it would skip.
  Hypothetical indexes last for this conversation. Remove one with DROP HYPOTHETICAL INDEX.
- Reference: system.documentation (name, type, description) covers functions, codecs, data types
  and index types. system.codecs, system.data_skipping_index_types and system.merge_tree_settings
  list the options.

Write table names as {{table_name}}. Replace query parameters with values. SETTINGS clauses are not
allowed. Long results are cut off, so aggregate or use LIMIT. Queries that run longer than 30
seconds fail."""

PRACTICE_RUN = (
    "Try out structures and queries on a small sample of the data before submitting. Reports "
    "mistakes, wrong answers, the estimated size of each structure on the full data, and whether "
    "they fit the storage limit together. It does not report speed. You can try only some of them. "
    "Nothing is kept afterward, so submit_design must include everything."
)

SUBMIT_DESIGN = (
    "Submit your design and finish. If something is malformed you will see why and can submit "
    "again. Does not count as a question."
)
