# Bespoke Schema

Searches for structures to add to a ClickHouse database (materialized views, re-sorted copies,
projections and skip indexes) that trade extra storage for faster queries. The workload is a set of
parameterized queries, and the original tables are never changed.

A language model questions the database, then submits one complete design for a storage limit.
The design is built in full, checked against the original answers, and timed.

The goal is to compare where the ideas come from: a language model or classical rules.
Everything after the idea is shared, so the comparison is fair.

**Status:** the LLM proposer has had real trial runs only in an earlier form, when it submitted a
design for every storage limit at once. Each run now targets one limit. The rules baseline is not
written.

## Quick start

Needs Docker and [uv](https://docs.astral.sh/uv/).

```sh
docker compose up -d --wait
uv run bespoke-schema load
uv run pytest
```

Then let a language model question the database and propose a design. **This calls the Claude API
and costs money**, with a limit set in the config file.

```sh
uv run bespoke-schema interrogate --storage-limit 1.5   # one run per storage limit
```

Or let Claude Code be the designer, on a Claude subscription instead of the API. It works in an empty
folder with two commands, and its design is measured the same way. See
[Designing with Claude Code](docs/claude-code-designer.md).

```sh
scripts/designer/run.sh configs/dev.toml my-run
```

Settings are in `configs/dev.toml`. Pass another file with `--config` before the command name.
Run one command at a time, because they share the `scratch` database.

### Without Docker

On a server, run ClickHouse directly instead of `docker compose up`. This needs no root access and uses
the same version and port. Everything is kept in `data/clickhouse/`.

```sh
scripts/clickhouse.sh start     # also: stop, status
```

## Documentation

- [How it works](docs/README.md): the ideas, the evaluation steps, the scoring and the limitations
- [Source code guide](src/README.md): what each directory and file contains

## Passwords

The default passwords are only suitable for a server that accepts local connections only. For any
other server, set `CLICKHOUSE_ADMIN_PASSWORD`, `CLICKHOUSE_BUILDER_PASSWORD` and
`CLICKHOUSE_EXPLORER_PASSWORD`.
