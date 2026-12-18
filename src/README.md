# Source code guide

What exists today, and where to find it. For setup and commands, see the
[main README](../README.md). For how the system works, see the [docs](../docs/README.md).

**Working:** load data, and run a multi-round search using handwritten proposals.

**Works, but not yet run with a real model in its current form:** the LLM proposer, which submits one
complete design for one storage limit per run.

**Not written yet:** the rules baseline.

## How the pieces fit together

```
propose -> validate -> plan -> build -> check -> measure -> solve -> verify
propose/   |------------------ evaluate/ ----------------|  optimize/  evaluate/
   ^                                                                     |
   +------------------- search.py repeats until done --------------------+
```

`evaluate/` tests ideas on a real database. `optimize/` picks the best combinations from the
results, and `evaluate/` then builds and measures those complete designs. The LLM submits complete
designs itself, so those go straight from validate to verify.

## Directory structure

```
src/bespoke_schema/
├── cli.py                 the commands: load, evaluate, search, interrogate, noise
├── config.py              settings, read from a TOML file such as configs/dev.toml
├── search.py              the search loop
├── budget.py              tracks the database time a search has spent
├── run_store.py           saves each search as readable files in runs/
├── report.py              formats results as text for the terminal
│
├── model/                 the data types every other directory uses
│   ├── structure.py       Table, Projection, SkipIndex: things we add to speed up queries
│   ├── query_option.py    QueryOption: one way to answer a query
│   ├── proposal.py        Proposal: a batch of ideas, and how to read one from a file
│   ├── workload.py        Workload and Template: base tables and parameterized queries
│   └── results.py         sizes, latencies, rejections, and complete designs
│
├── workload/              prepares the data and queries
│   ├── data_loader.py     generates TPC-H with DuckDB and loads it into ClickHouse
│   ├── loader.py          reads a workload directory such as workloads/tpch
│   └── sampler.py         draws parameter values for the train, check and test splits
│
├── engine/                the connection to ClickHouse
│   ├── client.py          sends SQL; returns rows, server time and data read
│   ├── names.py           fills in {{table}} placeholders
│   ├── setup.py           creates the databases and restricted users
│   ├── logs.py            wipes ClickHouse's logs before a language model run
│   └── users.sql          what each restricted user may do
│
├── evaluate/              turns a proposal into measurements we can trust
│   ├── validator.py       rejects malformed proposals before any SQL runs
│   ├── planner.py         decides which queries to try with each structure
│   ├── builder.py         creates structures in a scratch database, then drops them
│   ├── checker.py         compares answers with the original query
│   ├── measurer.py        times queries over many parameter values
│   ├── evaluator.py       runs the steps above, for proposals and complete designs
│   ├── practice.py        tries ideas on a small sample, and estimates full sizes
│   ├── cache.py           reuses earlier measurements
│   └── setup.py           connects these modules using a config
│
├── optimize/              chooses designs; never touches the database
│   ├── selector.py        finds the fastest design under a storage limit
│   └── frontier.py        builds and scores the curve, and picks designs to verify
│
└── propose/               where ideas come from
    ├── base.py            what a proposer sees (SearchState) and returns (Proposal)
    ├── scripted.py        plays back handwritten proposals, one per round
    └── llm/               a language model asks questions, then submits a complete design
        ├── proposer.py        runs the conversation and enforces its limits
        ├── prompts.py         all the text we write for the model, and nothing else
        ├── opening_message.py fills in the first message from the workload
        ├── tools.py           defines the tools the model can call, and their inputs
        ├── submission.py      turns what the model submits into a proposal
        ├── questions.py       runs the model's queries and practice runs
        ├── claude.py          calls the API and adds up the cost
        └── transcript.py      saves the conversation
```

## Where to start reading

1. `model/structure.py` and `model/query_option.py`: the two core ideas
2. `workloads/tpch/example_proposal.toml`: a complete proposal
3. `evaluate/evaluator.py`: how a proposal becomes measurements
4. `optimize/selector.py`: how measurements become designs
5. `search.py` and `propose/base.py`: how rounds connect, and what a new proposer must do

## Planned

| Location | Purpose |
|---|---|
| `propose/rules/` | Baseline that generates ideas from fixed rules |
| `propose/llm/` | A version that also learns from measurements, over several rounds |
