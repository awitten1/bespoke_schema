# Workloads

A workload is a folder with the tables and queries to optimize for:

```
workloads/tpch/
  schema/*.sql       one file per table: columns, types and original sort order
  templates/*.sql    one file per query
  workload.toml      each query's weight, and how to pick its parameter values
```

## The current workload

`workloads/tpch` uses the standard TPC-H tables with three queries of our own:

| Template | Difficulty | Why |
|---|---|---|
| `discount_cost` | Easy to precompute | Few distinct parameter values, and sums combine freely |
| `segment_revenue` | Medium | Joins five tables and has a free date range, but sums still combine |
| `brand_price_profile` | Hard | Four range filters, plus a median and distinct count that do not combine |

"Combine" means that totals for small groups can be added to get the total for a larger one. A yearly
sum is the sum of its days, but a yearly median cannot be worked out from daily medians.

Language models know TPC-H well, so results on it may reflect memorized advice. It is for development
and reference. Claims about finding new designs need a new benchmark, which is not designed yet.

## Parameter values

`workload.toml` gives each parameter a sampler:

| Sampler | Picks |
|---|---|
| `uniform_int` | A whole number in a range |
| `int_range` | A low and a high number |
| `date_range` | A start and an end date |
| `values_from_query` | A value that exists in the data |

Values are drawn from a fixed seed, so every run uses the same ones. They are split into four groups:

| Split | Used for |
|---|---|
| **train** | Timing queries during a search |
| **check** | Confirming correct answers; also includes edge cases |
| **practice** | The same as check, but for practice runs, which the language model can see |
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
lets a language model study which parameter values are common. `query_history_runs` in the config file
sets how many.

## Adding a query

1. Add `templates/<name>.sql`. Write tables as `{{lineitem}}` and parameters as `{start:Date}`. Give the
   rows a fixed order, because the correctness check compares order too.
2. Add a `[templates.<name>]` section to `workload.toml`, with a weight and a sampler for each parameter.

Loading the workload fails with an error if the parameters in the two files do not match.
