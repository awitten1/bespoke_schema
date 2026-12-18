"""The model is scripted, but its questions and practice runs use the real database."""

import math
import re
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from fake_claude import FakeClaude, reply

from bespoke_schema.budget import Budget
from bespoke_schema.engine.logs import wipe_logs
from bespoke_schema.evaluate.setup import create_explorer, create_practice
from bespoke_schema.model.proposal import proposal_to_dict, read_proposal
from bespoke_schema.optimize.selector import original_design
from bespoke_schema.propose.base import SearchState
from bespoke_schema.propose.llm.opening_message import opening_message
from bespoke_schema.propose.llm.proposer import LlmProposer
from bespoke_schema.propose.llm.questions import Questions
from bespoke_schema.propose.llm.submission import read_submission
from bespoke_schema.propose.llm.transcript import Transcript

pytestmark = pytest.mark.integration

EXAMPLE = read_proposal(Path("workloads/tpch/example_proposal.toml"))


def submission():
    """The handwritten example, in the form the model sends: one query per template."""
    content = proposal_to_dict(EXAMPLE)
    one_per_template = {option["template"]: option for option in content.pop("options")}
    queries = [{"template": o["template"], "sql": o["sql"]} for o in one_per_template.values()]
    # The last discount_cost query reads the copy, so nothing reads this view.
    tables = [table for table in content["tables"] if table["name"] != "yearly_discounts"]
    return content | {"tables": tables, "queries": queries}


SUBMITTED = [s for s in EXAMPLE.structures if s.name != "yearly_discounts"]


@pytest.fixture
def ask(admin, config, setup, tmp_path):
    """Make the scripted model send these calls, then submit. Returns the answers it saw."""
    workload, evaluator = setup
    explorer = create_explorer(config)
    practice = create_practice(config, workload)

    def converse(*calls):
        claude = FakeClaude(reply(*calls), reply(("submit_design", submission())))
        proposer = LlmProposer(
            claude,
            Questions(
                explorer, practice, workload, config.server.databases, config.llm.storage_limit
            ),
            config.llm,
            opening_message(workload, 1000, config.llm.storage_limit, 100, explorer.version),
            Budget(1000),
            Transcript(tmp_path / "transcript.jsonl"),
            wipe_logs=lambda: wipe_logs(admin),
        )
        state = SearchState(evaluator.evaluate_original(), None, 1000)
        proposal = proposer.propose(state)
        assert list(proposal.structures) == SUBMITTED and len(proposal.designs) == 1
        return claude.last_answers()

    return converse


def query(sql):
    return "run_query", {"sql": sql}


def test_useful_questions_work(ask):
    count, plan, sizes, columns = ask(
        query("SELECT count() AS n FROM {{lineitem}}"),
        query("EXPLAIN indexes = 1 SELECT * FROM {{orders}} WHERE o_orderkey = 5"),
        query("SELECT table, sum(bytes_on_disk) FROM system.parts GROUP BY table ORDER BY table"),
        query("SELECT * FROM {{lineitem}}"),
    )
    assert count.startswith("n\n60175")
    assert "PrimaryKey" in plan
    assert "lineitem" in sizes
    assert "only the first 200 rows" in columns or "too long" in columns


ONE_DAY = "SELECT count() FROM {{lineitem}} WHERE l_shipdate = '1994-01-01'"


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SHOW TABLES", "query_history"),
        ("SELECT sum(rows) FROM system.parts WHERE database = currentDatabase()", "("),
        (
            "SELECT template, count() FROM {{query_history}} GROUP BY template",
            "discount_cost\t1000",
        ),
        ("SELECT estimateCompressionRatio('Delta, ZSTD')(l_shipdate) FROM {{lineitem}}", "1."),
        (ONE_DAY, "(read 60,175 rows and"),
        ("EXPLAIN ESTIMATE " + ONE_DAY, "lineitem"),
        ("EXPLAIN ANALYZE " + ONE_DAY, "Granules"),
        ("SELECT name FROM system.codecs", "DoubleDelta"),
        ("SELECT name FROM system.data_skipping_index_types", "bloom_filter"),
        ("SELECT name FROM system.tokenizers", "ngrams"),
        ("SELECT name FROM system.merge_tree_settings", "index_granularity"),
        ("SELECT description FROM system.documentation WHERE name = 'T64'", "bit matrix"),
        ("SELECT count() FROM system.projections", "0"),
        ("SELECT count() FROM system.data_skipping_indices", "("),
        ("SELECT getSetting('max_threads'), getSetting('use_query_condition_cache')", "4\tFalse"),
    ],
)
def test_every_kind_of_question_we_suggest_works(ask, sql, expected):
    (answer,) = ask(query(sql))
    assert not answer.startswith("Error") and expected in answer


def test_hypothetical_indexes_last_between_questions_but_not_between_runs(ask, config):
    create = "CREATE HYPOTHETICAL INDEX h ON {{lineitem}} (l_orderkey) TYPE minmax GRANULARITY 1"
    drop = "DROP HYPOTHETICAL INDEX h ON {{lineitem}}"
    created, estimate, dropped = ask(query(create), query("EXPLAIN WHATIF " + ONE_DAY), query(drop))
    assert created.startswith("Done.") and dropped.startswith("Done.")
    assert "With h (minmax, hypothetical)" in estimate
    later_run = create_explorer(config)
    assert later_run.query("SELECT count() FROM system.hypothetical_indexes").rows == [(0,)]


def test_questions_cannot_change_anything_or_see_other_databases(ask):
    for answer in ask(
        query("DROP TABLE {{part}}"),
        query("INSERT INTO {{part}} SELECT * FROM {{part}}"),
        query("SELECT count() FROM test_practice.part"),
        query("SELECT count() FROM system.errors"),
        query("SELECT 1 SETTINGS max_execution_time = 9999"),
        query("ALTER TABLE {{part}} ADD INDEX i p_size TYPE minmax"),
        query("SELECT * FROM url('http://127.0.0.1:8123/ping', 'TSV', 'x String')"),
    ):
        assert answer.startswith("Error")


def test_practice_estimates_full_sizes_and_catches_wrong_answers(ask, config, setup):
    workload, evaluator = setup
    good, wrong = submission(), submission()
    assert wrong["queries"][0]["template"] == "discount_cost"
    wrong["queries"][0]["sql"] = wrong["queries"][0]["sql"].replace("<", "<=")
    passed, failed = ask(("practice_run", good), ("practice_run", wrong))
    assert "every query gave the right answers" in passed
    assert re.search(r"Estimated total storage: 1\.\d+x the base tables, (within|OVER)", passed)
    assert "discount_cost using lineitem_by_ship_date: Wrong result" in failed

    result = create_practice(config, workload).try_out(EXAMPLE, evaluator.evaluate_original())
    actual = evaluator.evaluate(EXAMPLE, evaluator.evaluate_original()).sizes
    copy = "lineitem_by_ship_date"
    assert result.estimated_bytes[copy] == pytest.approx(actual[copy], rel=0.35)


def test_practice_leaves_nothing_behind(ask, scratch_tables):
    ask(("practice_run", submission()))
    assert scratch_tables() == []


def test_submitted_designs_are_built_and_measured(config, setup):
    workload, evaluator = setup
    proposal, problems = read_submission(submission(), workload, 1.5)
    assert problems == []
    broken = replace(
        proposal.structures[1],
        name="broken",
        create_body="(x Nonsense) ENGINE = MergeTree ORDER BY x",
    )
    known = {**workload.base_tables, **{s.name: s for s in (*proposal.structures, broken)}}
    design = proposal.designs[0]

    good = evaluator.verify(design, known, "train")
    assert good.rejections == () and set(good.latencies) == set(workload.templates)

    unbuildable = replace(design, structures=design.structures | {"broken"})
    failed = evaluator.verify(unbuildable, known, "train")
    assert failed.time_ms == math.inf and "Nonsense" in failed.rejections[0].reason


def test_logs_show_practice_runs_but_not_the_values_that_check_final_answers(
    ask, admin, config, setup
):
    workload, evaluator = setup
    pool = evaluator.evaluate_original()
    evaluator.verify(original_design(pool, workload), pool.structures, "train")
    unseen = submission()  # a changed query, because cached practice runs leave no logs
    for entry in unseen["queries"]:
        entry["sql"] += " /* new */"
    ask(("practice_run", unseen))
    admin.command("SYSTEM FLUSH LOGS")
    explorer = create_explorer(config)

    def times_logged(binding):
        # The log stores a date as its number of days since 1970.
        start, end = ((binding[name] - date(1970, 1, 1)).days for name in ("start", "end"))
        both = f"query LIKE '%({start},%Date%' AND query LIKE '%({end},%Date%'"
        return explorer.query(f"SELECT count() FROM system.query_log WHERE {both}").rows[0][0]

    bindings = workload.templates["brand_price_profile"].bindings
    drawn = config.samples.practice  # the edge cases after these are the same in both splits
    assert all(times_logged(binding) > 0 for binding in bindings["practice"][:drawn])
    assert all(times_logged(binding) == 0 for binding in bindings["check"][:drawn])
