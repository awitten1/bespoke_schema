"""Runs the conversation: the model asks questions, then submits one design for the storage limit.

The conversation is only ever added to. Editing earlier messages would invalidate the model's
saved reasoning and the prompt cache.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from anthropic.types import Message, ToolUseBlock

from bespoke_schema.budget import Budget
from bespoke_schema.config import LlmConfig
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.results import Pool
from bespoke_schema.propose.base import SearchState
from bespoke_schema.propose.llm.claude import Claude
from bespoke_schema.propose.llm.opening_message import fill_in
from bespoke_schema.propose.llm.prompts import (
    CUT_OFF,
    NO_MORE_QUESTIONS,
    SUBMIT_REMINDER,
    SYSTEM_PROMPT,
)
from bespoke_schema.propose.llm.questions import Questions, format_problems
from bespoke_schema.propose.llm.tools import tools_for
from bespoke_schema.propose.llm.transcript import Transcript

EXTRA_REPLIES = 10  # beyond one per question, for submitting and for fixing mistakes
WRAP_UP_AT = 0.8  # stop answering questions here, which leaves money for the submission


@dataclass(frozen=True)
class Summary:
    outcome: str
    questions: int
    question_seconds: float
    replies: int
    dollars: float


class LlmProposer:
    def __init__(
        self,
        claude: Claude,
        questions: Questions,
        settings: LlmConfig,
        opening_message: str,
        budget: Budget,
        transcript: Transcript,
        wipe_logs: Callable[[], None],
    ):
        """`wipe_logs` is called just before the first question, so no earlier run is visible."""
        self._claude = claude
        self._questions = questions
        self._settings = settings
        self._opening_message = opening_message
        self._budget = budget
        self._transcript = transcript
        self._wipe_logs = wipe_logs
        self._replies = 0
        self._outcome = "not started"

    @property
    def summary(self) -> Summary:
        return Summary(
            outcome=self._outcome,
            questions=self._questions.asked,
            question_seconds=self._questions.seconds,
            replies=self._replies,
            dollars=self._claude.dollars,
        )

    def propose(self, state: SearchState) -> Proposal | None:
        if state.rounds:
            return None  # the model submits only once
        self._wipe_logs()
        proposal = self._converse(state.pool)
        self._budget.charge("questions", self._questions.seconds)
        self._transcript.add("end", **asdict(self.summary))
        return proposal

    def _converse(self, pool: Pool) -> Proposal | None:
        tools = tools_for(self._settings.max_questions)
        messages: list[dict[str, Any]] = [{"role": "user", "content": self._opening_message}]
        self._transcript.add(
            "start", settings=asdict(self._settings), system=SYSTEM_PROMPT, tools=tools
        )
        self._transcript.add("user", content=self._opening_message)

        while self._replies < self._settings.max_questions + EXTRA_REPLIES:
            if self._claude.dollars >= self._settings.max_dollars:
                return self._stop("reached the spending limit without a valid submission")
            reply = self._claude.reply(SYSTEM_PROMPT, tools, messages)
            self._replies += 1
            self._transcript.add("assistant", **reply.model_dump(mode="json", exclude={"role"}))
            if reply.stop_reason == "refusal":
                return self._stop("the model declined to continue")
            if reply.stop_reason == "schema_enforcement_failed":
                continue  # its tool calls may not fit our schemas, so drop the reply and ask again

            answers, proposal = self._respond(reply, pool)
            if proposal:
                return self._stop("submitted its design", proposal)
            messages += [
                {"role": "assistant", "content": reply.content},
                {"role": "user", "content": answers},
            ]
            self._transcript.add("user", content=answers)
        return self._stop("reached the reply limit without a valid submission")

    def _stop(self, outcome: str, proposal: Proposal | None = None) -> Proposal | None:
        self._outcome = outcome
        return proposal

    def _respond(self, reply: Message, pool: Pool) -> tuple[list[dict[str, Any]], Proposal | None]:
        """Answer every tool call. Also returns the proposal, once a valid submission arrives."""
        calls = [block for block in reply.content if isinstance(block, ToolUseBlock)]
        if not calls:
            return [{"type": "text", "text": SUBMIT_REMINDER}], None

        answers = []
        for call in calls:
            if reply.stop_reason == "max_tokens":
                text = CUT_OFF
            elif call.name == "submit_design":
                proposal, problems = self._questions.read(call.input, pool)
                if not problems:
                    return [], proposal
                text = format_problems(problems)
            else:
                text = self._answer(call, pool)
            answers.append({"type": "tool_result", "tool_use_id": call.id, "content": text})
        return answers, None

    def _answer(self, call: ToolUseBlock, pool: Pool) -> str:
        if reason := self._why_no_more_questions():
            return fill_in(NO_MORE_QUESTIONS, reason=reason)
        text = self._questions.answer(call.name, call.input, pool)
        left = self._settings.max_questions - self._questions.asked
        return f"{text}\n\n({left} questions left)"

    def _why_no_more_questions(self) -> str | None:
        settings = self._settings
        if self._questions.asked >= settings.max_questions:
            return "there are no questions left"
        if self._questions.seconds >= settings.max_question_minutes * 60:
            return "the database time for questions has run out"
        if self._claude.dollars >= settings.max_dollars * WRAP_UP_AT:
            return "the spending limit is close"
        return None
