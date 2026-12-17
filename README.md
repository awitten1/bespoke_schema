# Bespoke Schema

Searches for ClickHouse physical designs (sort orders, materialized views, projections, skip
indexes, codecs) that trade storage for query time on a workload of parameterized queries.

The goal is to compare where the ideas come from: a language model or classical rules.
Everything after the idea is shared, so the comparison is fair.

**Status:** the search loop works with handwritten proposals. The rules baseline and the LLM proposer
are not written yet.

## Quick start

Needs Docker and [uv](https://docs.astral.sh/uv/).

```sh
docker compose up -d --wait
uv run bespoke-schema load
uv run bespoke-schema evaluate workloads/tpch/example_proposal.toml
uv run bespoke-schema search workloads/tpch/example_search/*.toml
uv run bespoke-schema noise     # how much do timings vary on this machine?
uv run pytest
```

Settings are in `configs/dev.toml`. Pass another file with `--config` before the command name.
Run one command at a time, because they share the `scratch` database.

## Documentation

- [How it works](docs/README.md): the ideas, the evaluation steps, the search loop and its limitations
- [Source code guide](src/README.md): what each directory and file contains

## Passwords

The default passwords are only suitable for the local Docker server. For any
other server, set `CLICKHOUSE_ADMIN_PASSWORD`, `CLICKHOUSE_BUILDER_PASSWORD` and
`CLICKHOUSE_EXPLORER_PASSWORD`.
