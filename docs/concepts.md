# Concepts

## Template

A query with parameters, such as `{year:UInt16}`. A template stands for every query you can make by
filling in values, so a design has to work well for all of them, not just one.

## Structure

Something we add next to the base tables to speed up queries. There are three kinds:

| Kind | What it is | Does ClickHouse use it automatically? |
|---|---|---|
| `Table` | A separate table with a more useful copy of the data | No, a query has to read it |
| `Projection` | A re-sorted or summarized copy stored inside a table | Yes |
| `SkipIndex` | A small index for skipping blocks of rows | Yes |

A `Table` can hold totals, pre-joined tables, or a copy of some columns with a different sort order.
Materialized views are `Table`s here. They are filled once, because the data never changes.

**Base tables are never changed or removed.** Every structure is an addition that uses extra storage.

## Query option

One way to answer a template: some SQL, plus the names of the structures it `requires`. A template
usually ends up with several options, such as the original query, the original query helped by a new
projection, and a rewritten query on a new table.

## Proposal

A batch of ideas from a proposer: structures, query options and a short rationale. It can also include
complete designs. If it does not, the solver combines the pieces into designs.
[`example_proposal.toml`](../workloads/tpch/example_proposal.toml) is a complete one that uses every
kind of structure.

## Design

A complete answer. It has all the base tables, adds a set of structures, and picks one query option for
each template. Every design has two costs:

- **Storage:** the total compressed size of the base tables and everything added. A structure counts
  once, however many queries use it.
- **Time:** the average time of each template, multiplied by its weight and added up.

## Placeholders in SQL

| Written as | Meaning | Filled in by |
|---|---|---|
| `{{lineitem}}` | A table | Our code, just before the query is sent |
| `{year:UInt16}` | A query parameter | ClickHouse |

Table placeholders let us decide where each structure is built without changing the SQL.
