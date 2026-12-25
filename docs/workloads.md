# Workloads

A workload is a folder with the tables and queries to optimize for:

```
workloads/tpch/
  schema/*.sql       one file per table: columns, types and original sort order
  templates/*.sql    one file per query
  workload.toml      each query's weight, and how to pick its parameter values
```

## The workloads

There are two, on the same tables. The `directory` setting in the config file chooses one.

### `workloads/tpch`: three queries of our own

It uses the standard TPC-H tables with three queries of our own:

| Template | Difficulty | Why |
|---|---|---|
| `discount_cost` | Easy to precompute | Few distinct parameter values, and sums combine freely |
| `segment_revenue` | Medium | Joins five tables and has a free date range, but sums still combine |
| `brand_price_profile` | Hard | Four range filters, plus a median and distinct count that do not combine |

"Combine" means that totals for small groups can be added to get the total for a larger one. A yearly
sum is the sum of its days, but a yearly median cannot be worked out from daily medians.

### `workloads/tpch22`: the 22 standard TPC-H queries

`q01` to `q22` are the standard queries, written for ClickHouse, each weighted equally. Four things
differ from the specification:

- **Parameters come from the whole range of the data.** The specification draws from narrow sets,
  such as the 31 days of March 1995 for `q03`, or 16 word pairs for `q13`. A language model given
  those stored the answers for exactly the values that are drawn and fell back to the original query
  for the rest: correct for every value, but fast only for the few that were timed. So dates are any
  day from 1992 to 1998, numbers span their whole useful range, and the words of `q13` are any word
  found in order comments.
- **Row order is fixed.** Where the specification leaves ties open, such as the top 10 orders by
  revenue, extra sort columns settle them, because the correctness check compares order.
- **`q13` filters orders before the join**, because ClickHouse fills unmatched rows of a left join with
  zeros by default.
- **Dates are full dates.** The specification draws the first day of a month, quarter or year. The
  templates accept any date.

With the specification's own validation parameters, all 22 return the same rows as DuckDB's reference
implementation at scale factor 1.

Both workloads share the schema folder, so switching between them needs no reload of the tables. It
does need a new `query_history`, which `bespoke-schema load` creates.

Language models know TPC-H well, so results on either workload may reflect memorized advice. They are
for development and reference. Claims about finding new designs need a new benchmark, which is not
designed yet.

## Parameter values

`workload.toml` gives each parameter a sampler:

| Sampler | Picks |
|---|---|
| `uniform_int` | A whole number in a range |
| `int_range` | A low and a high number |
| `date_range` | A start and an end date |
| `date` | One date, optionally always the first day of a month, quarter or year |
| `values_from_query` | A value that exists in the data |
| `rows_from_query` | Values for several parameters that belong together, such as a nation and its region |

Each sampler also lists edge cases for the correctness check, such as a number far outside the range
that is drawn, a text value that does not exist, or a date before all the data. A rewritten query has
to give the right answer for those too.

Values are drawn from a fixed seed, so every run uses the same ones. They are split into four groups:

| Split | Used for |
|---|---|
| **train** | Timing queries during a search; hidden from the language model |
| **check** | Confirming correct answers; also includes edge cases |
| **practice** | The same as check, but for practice runs, which the language model can see; its first few values are the examples in the prompt |
| **test** | Final results only. Nothing uses it during a search |

Keeping **test** separate shows whether a design works for values it was not tuned on.

## Data

`bespoke-schema load` generates TPC-H data with DuckDB, saves it as Parquet files in `data/`, and loads
it into ClickHouse. `scale_factor` in the config file sets the size: 1.0 is about 6 million `lineitem`
rows. Loading replaces the existing source tables.

It also fills the `practice` database with a small sample. `practice_fraction` in the config file sets
its size, and `[practice_keys]` in `workload.toml` lists the tables to shrink and the column that
decides which rows to keep. Other tables are copied whole.

Finally, it fills `query_history` in the source database with made-up past runs of each template. This
lets a language model study the range of values each parameter takes. `query_history_runs` in the config file
sets how many.

## Adding a query

1. Add `templates/<name>.sql`. Write tables as `{{lineitem}}` and parameters as `{start:Date}`. Give the
   rows a fixed order, because the correctness check compares order too.
2. Add a `[templates.<name>]` section to `workload.toml`, with a weight and a sampler for each parameter.

Loading the workload fails with an error if the parameters in the two files do not match.
