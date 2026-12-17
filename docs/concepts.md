# Concepts

## Template

A query with parameters, such as `{year:UInt16}`. A template stands for every query you can make by
filling in values, so a design has to work well for all of them, not just one.

## Structure

Something that takes up storage. There are three kinds:

| Kind | What it is | Does ClickHouse use it automatically? |
|---|---|---|
| `Table` | A new layout of a base table, or a materialized view | Layout: yes, in our setup. View: no |
| `Projection` | A re-sorted or summarized copy stored inside a table | Yes |
| `SkipIndex` | A small index for skipping blocks of rows | Yes |

A **layout** holds the same rows and columns as a base table, but with a different sort order, data
types or compression. It has `replaces` set to the base table's name. Queries written for the base
table are pointed at the layout instead.

A **view** holds derived data, such as totals or pre-joined tables. Its `replaces` is empty, and a
query has to name it to use it.

Views here are ordinary tables that are filled once. The data never changes, so there is nothing to
keep up to date.

## Query option

One way to answer a template: some SQL, plus the names of the structures it `requires`. A template
usually ends up with several options, such as the original query, the original query on a new layout,
and a rewritten query on a view.

## Proposal

A batch of ideas from a proposer: structures, query options and a short rationale.
[`example_proposal.toml`](../workloads/tpch/example_proposal.toml) is a complete one that uses every
kind of structure.

## Design

A complete answer. It keeps a set of structures, with exactly one layout of each base table, and picks
one query option for each template. Every design has two costs:

- **Storage:** total compressed size, including the base tables. A well-compressed layout can make a
  design *smaller* than the original.
- **Time:** the average time of each template, multiplied by its weight and added up.

## Placeholders in SQL

| Written as | Meaning | Filled in by |
|---|---|---|
| `{{lineitem}}` | A table | Our code, just before the query is sent |
| `{year:UInt16}` | A query parameter | ClickHouse |

Table placeholders let the same SQL run against the original table or a new layout of it.
