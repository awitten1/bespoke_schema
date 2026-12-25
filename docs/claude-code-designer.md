# Designing with Claude Code

`bespoke-schema interrogate` talks to a language model through the Claude API, with our own tools and
our own conversation loop. A coding agent can do the same job with far less machinery: give it the
instructions and two commands, let it write a design to a file, and measure that file exactly as
before. The measuring is the part that must not change, so it stays in our code.

```sh
scripts/designer/run.sh configs/dev.toml my-run                 # Claude Sonnet 5.6
scripts/designer/run.sh configs/dev.toml my-run claude-opus-5-6
```

This needs [Claude Code](https://claude.com/claude-code) installed and signed in, and the data loaded
with `bespoke-schema load`. It uses the Claude subscription that Claude Code is signed in with, not an
API key. The storage limit is `storage_limit` in the config file.

## What happens

1. A new, empty folder is made, by default `/var/tmp/designer/<name>`.
2. `bespoke-schema brief` writes the instructions to `BRIEF.md` there. They are the same instructions
   that `interrogate` sends, ending with how to use the two commands. It also wipes the server's logs.
3. Claude Code runs in that folder without a person, until it has written `design.json`.
4. `bespoke-schema score` builds the design in full, checks its answers and times it, and saves a run
   like any other.

The designer has two commands:

| Command | What it does |
|---|---|
| `ask FILE` | Runs the one read-only statement in the file and prints the result |
| `practice FILE` | Tries out the design in the file on the small sample; reports mistakes, wrong answers and estimated sizes, but not speed |

They are the tools `run_query` and `practice_run` of [interrogation](interrogation.md), with the same
limits. `design.json` has the same shape as a submission there.

## What the designer cannot see

This repository holds the hidden parameter values (the samplers and their seed), earlier designs with
their timings, and the checking code. A designer that reads them can fit its design to the test. So
Claude Code starts outside the repository and is denied:

- reading anything in the repository, its `data` and `runs` folders, or your home folder,
- every shell command except `ask` and `practice`,
- the web and sub-agents.

**This is enforced by Claude Code's permission rules, not by the operating system.** The agent runs as
you, so a mistake in the rules would let it read those files. For a stronger guarantee, run it as a
separate user that has no access to them.

Other limits:

- There is no hard cap on questions. The instructions ask for at most `max_questions` commands.
- Claude Code adds its own system prompt and chooses its own effort, so a run is not the same model
  setup as `interrogate` with the same model.
- The session log, `session.jsonl` in the designer's folder, has no readable reasoning. Only the notes
  the model writes between commands are there.

## Scoring a design from anywhere

`score` does not care who wrote the file, so a design written by hand or by another tool is measured
the same way:

```sh
uv run bespoke-schema score design.json --storage-limit 2 --name my-design
```

## One run so far

The 22 TPC-H queries at scale factor 50 with a 2x limit, on one server with 16 threads. One run of
each, so small differences mean nothing.

| Designer | Storage | Total time | Faster by | Questions |
|---|---|---|---|---|
| Original tables | 22,143 MiB | 34,712 ms | | |
| `interrogate`, Claude Sonnet 5.6 | 37,712 MiB (1.70x) | 1,273 ms | 27x | 40 |
| Claude Code, Claude Sonnet 5.6 | 39,813 MiB (1.80x) | 1,376 ms | 25x | 19 |
