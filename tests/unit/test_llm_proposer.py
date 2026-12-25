"""The conversation runs against a scripted model, so these tests never call the API."""

import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import anthropic
import pytest
from examples import WORKLOAD
from fake_claude import FakeClaude, reply

from bespoke_schema.budget import Budget
from bespoke_schema.config import load_config
from bespoke_schema.engine.client import EngineError, QueryResult
from bespoke_schema.evaluate.practice import PracticeResult
from bespoke_schema.model.results import Pool, Rejection
from bespoke_schema.propose.base import SearchState
from bespoke_schema.propose.from_file import FileProposer
from bespoke_schema.propose.llm.claude import Claude, dollars_for
from bespoke_schema.propose.llm.opening_message import opening_message, without_comments
from bespoke_schema.propose.llm.proposer import LlmProposer
from bespoke_schema.propose.llm.questions import MAX_ROWS, Questions, format_practice, format_rows
from bespoke_schema.propose.llm.submission import read_submission
from bespoke_schema.propose.llm.tools import tools_for
from bespoke_schema.propose.llm.transcript import Transcript

SETTINGS = load_config(Path("configs/dev.toml")).llm
LIMIT = 1.25
EMPTY = {"rationale": "", "tables": [], "projections": [], "skip_indexes": [], "queries": []}
VIEW = {
    "name": "v",
    "create_body": "(x UInt8) ENGINE = MergeTree ORDER BY x",
    "populate_sql": "SELECT x FROM {{sales}}",
}
READS_VIEW = {"template": "totals", "sql": "SELECT x FROM {{v}}"}
GOOD = EMPTY | {"tables": [VIEW], "queries": [READS_VIEW]}
INVALID = EMPTY | {"tables": [VIEW]}
ASK = ("run_query", {"sql": "SELECT count() FROM {{sales}}"})


class FakeExplorer:
    def __init__(self):
        self.queries = []

    def query(self, sql) -> QueryResult:
        self.queries.append(sql)
        if "broken" in sql:
            raise EngineError("Unknown column")
        return QueryResult(("count()",), [(42,)], 1, 1, 1)


class FakePractice:
    def try_out(self, proposal, pool) -> PracticeResult:
        return PracticeResult({"v": 1234}, (Rejection("totals", "Wrong result"),), 1)


def run(tmp_path, claude, **settings):
    """Returns the proposal, the proposer, and the questions asked of the database."""
    explorer = FakeExplorer()
    databases = ("source", "scratch", "practice")
    questions = Questions(explorer, FakePractice(), WORKLOAD, databases, LIMIT)
    budget = Budget(1000)
    proposer = LlmProposer(
        claude,
        questions,
        replace(SETTINGS, **settings),
        "Design something.",
        budget,
        Transcript(tmp_path / "transcript.jsonl"),
        wipe_logs=lambda: explorer.queries.append("(logs wiped)"),
    )
    state = SearchState(
        Pool(dict(WORKLOAD.base_tables), {"sales": 5000, "products": 5000}, ()), None, 1000
    )
    proposal = proposer.propose(state)
    assert budget.spent["questions"] == proposer.summary.question_seconds
    first, *queries = explorer.queries
    assert first == "(logs wiped)"  # before any question
    return proposal, proposer.summary, queries


def test_the_model_can_ask_and_then_submit(tmp_path):
    claude = FakeClaude(reply(ASK), reply(("submit_design", GOOD)))
    proposal, summary, queries = run(tmp_path, claude)
    assert [d.storage_limit for d in proposal.designs] == [LIMIT]
    assert queries == ["SELECT count() FROM source.sales"]
    cost = "(read 1 rows and 1 bytes in 1.0 ms)"
    assert claude.last_answers() == [f"count()\n42\n{cost}\n\n(99 questions left)"]
    assert (summary.outcome, summary.questions) == ("submitted its design", 1)


def test_every_call_in_one_reply_gets_its_own_answer(tmp_path):
    broken = ("run_query", {"sql": "SELECT broken"})
    missing = ("run_query", {"sql": "SELECT * FROM {{nowhere}}"})
    claude = FakeClaude(reply(ASK, broken, missing), reply(("submit_design", GOOD)))
    _, summary, _ = run(tmp_path, claude)
    ids = [answer["tool_use_id"] for answer in claude.messages[-1]["content"]]
    assert ids == ["call_0", "call_1", "call_2"] and summary.questions == 3
    first, second, third = claude.last_answers()
    assert "42" in first and "Unknown column" in second and "unknown tables ['nowhere']" in third


def test_practice_reports_sizes_and_failures(tmp_path):
    trial = {key: value for key, value in GOOD.items() if key != "rationale"}
    claude = FakeClaude(reply(("practice_run", trial)), reply(("submit_design", GOOD)))
    _, summary, _ = run(tmp_path, claude)
    assert summary.question_seconds == 1  # what the practice run reported
    assert "v: 1,234 bytes" in claude.last_answers()[0]
    assert "1.123x the base tables, within the 1.25x limit" in claude.last_answers()[0]
    assert "totals: Wrong result" in claude.last_answers()[0]


def test_an_invalid_submission_can_be_fixed(tmp_path):
    claude = FakeClaude(reply(("submit_design", INVALID)), reply(("submit_design", GOOD)))
    proposal, summary, _ = run(tmp_path, claude)
    assert proposal and summary.questions == 0
    assert "v: no option reads this table" in claude.last_answers()[0]


def test_questions_stop_at_the_limit(tmp_path):
    claude = FakeClaude(reply(ASK, ASK, ASK), reply(("submit_design", GOOD)))
    proposal, _, queries = run(tmp_path, claude, max_questions=2)
    assert proposal and len(queries) == 2
    assert "no questions left" in claude.last_answers()[2]


def test_questions_stop_when_database_time_runs_out(tmp_path):
    claude = FakeClaude(reply(ASK, ASK), reply(("submit_design", GOOD)))
    _, _, queries = run(tmp_path, claude, max_question_minutes=1e-12)
    assert len(queries) == 1 and "database time" in claude.last_answers()[1]


def test_questions_stop_before_the_money_does(tmp_path):
    claude = FakeClaude(reply(ASK))
    proposal, summary, queries = run(tmp_path, claude, max_dollars=0.95)
    assert proposal is None and "spending limit" in summary.outcome
    assert summary.dollars == pytest.approx(1.0)  # the last reply ran over the limit
    assert len(queries) == 7  # later questions were refused, to leave money for submitting


def test_with_no_questions_the_model_can_only_submit(tmp_path):
    claude = FakeClaude(reply(("submit_design", GOOD)))
    assert run(tmp_path, claude, max_questions=0)[0]
    assert claude.tools == ["submit_design"]


def test_a_reply_without_a_tool_call_gets_a_reminder(tmp_path):
    claude = FakeClaude(reply(stop_reason="end_turn"), reply(("submit_design", GOOD)))
    assert run(tmp_path, claude)[0]
    assert "submit_design" in claude.last_answers()[0]


def test_a_reply_that_was_cut_off_is_not_run(tmp_path):
    cut_off = reply(("submit_design", {"rationale": "unfinish"}), stop_reason="max_tokens")
    claude = FakeClaude(cut_off, reply(("submit_design", GOOD)))
    assert run(tmp_path, claude)[0] and "cut off" in claude.last_answers()[0]


def test_a_reply_that_broke_the_tool_schemas_is_dropped_and_asked_for_again(tmp_path):
    # The installed SDK does not list this stop reason yet, so set it without validation.
    malformed = reply(("submit_design", {"tables": 1})).model_copy(
        update={"stop_reason": "schema_enforcement_failed"}
    )
    claude = FakeClaude(malformed, reply(("submit_design", GOOD)))
    proposal, summary, _ = run(tmp_path, claude)
    assert proposal and summary.replies == 2
    assert len(claude.messages) == 1  # the dropped reply never joins the conversation


def test_a_refusal_ends_the_run(tmp_path):
    proposal, summary, _ = run(tmp_path, FakeClaude(reply(stop_reason="refusal")))
    assert proposal is None and "declined" in summary.outcome


def test_a_model_that_never_submits_is_stopped(tmp_path):
    proposal, summary, _ = run(tmp_path, FakeClaude(reply(stop_reason="end_turn")), max_questions=3)
    assert proposal is None and summary.replies == 13


def test_the_transcript_records_everything(tmp_path):
    run(tmp_path, FakeClaude(reply(ASK), reply(("submit_design", GOOD))))
    lines = (tmp_path / "transcript.jsonl").read_text().splitlines()
    events = [json.loads(line) for line in lines]
    assert [e["event"] for e in events] == [
        "start", "user", "assistant", "user", "assistant", "end",
    ]  # fmt: skip
    assert events[2]["content"][0]["input"] == ASK[1]
    assert events[-1]["outcome"] == "submitted its design"


def test_long_results_are_cut_off():
    rows = [(number,) for number in range(MAX_ROWS + 1)]
    assert "only the first 200 rows" in format_rows(QueryResult(("n",), rows, 1, 1, 1))
    wide = format_rows(QueryResult(("text",), [("x" * 50_000,)], 1, 1, 1))
    assert len(wide) < 13_000 and "too long" in wide


def test_hints_in_query_comments_are_hidden_from_the_model():
    assert without_comments("-- Hard: do this\nSELECT 1\n") == "SELECT 1"


def test_the_opening_message_shows_only_practice_values_never_the_timed_ones():
    bindings = {"train": ({"x": 111},), "check": ({"x": 222},), "test": ({"x": 333},)}
    template = replace(
        WORKLOAD.templates["totals"], bindings={**bindings, "practice": ({"x": 444},)}
    )
    workload = replace(WORKLOAD, templates={"totals": template})
    message = opening_message(workload, 1000, LIMIT, 100, "1.2")
    assert "1.25 times that, 1,250 bytes" in message and "leaves 250 bytes" in message
    assert "x = 444" in message
    assert "111" not in message and "222" not in message and "333" not in message


def test_the_request_sent_to_the_api_and_its_cost():
    """Checks the real client against a fake server that streams one short reply."""
    requests = []
    start = reply().model_dump(mode="json") | {"content": [], "stop_reason": None}
    start["usage"] = {
        "input_tokens": 1_000_000,
        "cache_creation_input_tokens": 1_000_000,
        "cache_read_input_tokens": 1_000_000,
        "output_tokens": 0,
    }
    events = [
        {"type": "message_start", "message": start},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hi"}},
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": "end_turn", "stop_sequence": None},
            "usage": {"output_tokens": 1_000_000},
        },
        {"type": "message_stop"},
    ]
    body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)

    class FakeApi(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), FakeApi)
    threading.Thread(target=server.handle_request, daemon=True).start()
    client = anthropic.Anthropic(
        api_key="fake", base_url=f"http://127.0.0.1:{server.server_port}", max_retries=0
    )
    claude = Claude(SETTINGS, client)
    message = claude.reply("Be brief.", tools_for(100), [{"role": "user", "content": "Hello"}])

    server.server_close()

    assert message.content[0].text == "Hi"
    assert claude.dollars == pytest.approx(2.00 + 2.50 + 0.10 + 10.00)
    sent = requests[0]
    assert sent["model"] == "claude-sonnet-5-5" and sent["stream"] is True
    assert sent["output_config"] == {"effort": "medium"}
    assert sent["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert sent["cache_control"] == {"type": "ephemeral"}
    assert [tool["name"] for tool in sent["tools"]] == [
        "run_query", "practice_run", "submit_design",
    ]  # fmt: skip


def test_cost_without_caching():
    usage = reply().usage
    assert dollars_for(usage, SETTINGS.prices["claude-sonnet-5-5"]) == pytest.approx(12 / 1_000_000)


def test_long_prompts_cost_more_if_the_model_says_so():
    haiku = SETTINGS.prices["claude-haiku-5-5"]
    usage = reply().usage.model_copy(
        update={"input_tokens": 0, "cache_read_input_tokens": 100_000, "output_tokens": 1000}
    )
    short = dollars_for(usage, haiku)
    assert short == pytest.approx(0.001 + 0.0005)
    longer = usage.model_copy(update={"input_tokens": 1})
    assert dollars_for(longer, haiku) == pytest.approx(5 * (short + 1e-7))


def test_a_model_without_prices_is_refused_before_spending_anything():
    with pytest.raises(ValueError, match="Add prices for"):
        Claude(replace(SETTINGS, model="unknown"), client=object())


def test_templates_without_a_rewritten_query_keep_the_original():
    proposal, problems = read_submission(GOOD, WORKLOAD, LIMIT)
    (design,) = proposal.designs
    assert problems == [] and design.structures == {"sales", "products", "v"}
    assert design.storage_limit == LIMIT
    assert design.options["totals"].sql == READS_VIEW["sql"]
    assert design.options["brands"].sql == WORKLOAD.templates["brands"].sql


def test_only_one_query_per_template():
    _, problems = read_submission(GOOD | {"queries": [READS_VIEW, READS_VIEW]}, WORKLOAD, LIMIT)
    assert problems == ["There are two queries for 'totals'. Choose one."]


def test_practice_warns_about_a_design_that_does_not_fit():
    (design,) = read_submission(GOOD, WORKLOAD, LIMIT)[0].designs
    base_sizes = {"sales": 50, "products": 50}

    def describe(estimates):
        return format_practice(PracticeResult(estimates, (), 1), design, base_sizes)

    assert "1.250x the base tables, within the 1.25x limit" in describe({"v": 25})
    assert "1.260x the base tables, OVER the 1.25x limit" in describe({"v": 26})
    assert "unknown" in describe({"v": None}) and "unknown" in describe({})


def test_a_designer_in_a_shell_is_told_about_its_two_commands_and_the_file_to_write():
    message = opening_message(WORKLOAD, 1000, LIMIT, 100, "1.2", in_a_shell=True)
    assert "`ask FILE`" in message and "`practice FILE`" in message and "`design.json`" in message
    assert "at most 100 commands" in message and "submit_design" not in message


def test_a_design_from_a_file_is_proposed_once():
    proposal, problems = read_submission(GOOD, WORKLOAD, LIMIT)
    assert not problems
    proposer = FileProposer(proposal)
    assert proposer.propose(None) is proposal and proposer.propose(None) is None
