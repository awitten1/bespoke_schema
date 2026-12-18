"""The tools offered to the model. `strict` makes the API enforce these schemas."""

from typing import Any

from bespoke_schema.propose.llm import prompts

TEXT = {"type": "string"}


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _list_of(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": _object(properties)}


def _text(description: str) -> dict[str, Any]:
    return {"type": "string", "description": description}


# One design: everything listed is built, and the queries replace the original ones.
SUBMISSION = {
    "rationale": _text("Why you chose this design, and what you learned that led to it."),
    "tables": _list_of(
        {
            "name": TEXT,
            "create_body": _text(
                "Everything after CREATE TABLE name, such as "
                "'(day Date, total UInt64) ENGINE = MergeTree ORDER BY day'."
            ),
            "populate_sql": _text("A SELECT on {{base_table}} placeholders that fills the table."),
        }
    ),
    "projections": _list_of(
        {
            "name": TEXT,
            "host": _text("The table it belongs to."),
            "definition": _text("Such as 'SELECT day, sum(amount) GROUP BY day', with no FROM."),
        }
    ),
    "skip_indexes": _list_of(
        {
            "name": TEXT,
            "host": _text("The table it belongs to."),
            "definition": _text("Such as 'price TYPE minmax GRANULARITY 1'."),
        }
    ),
    "queries": _list_of(
        {
            "template": _text("The query template it answers. At most one query per template."),
            "sql": _text("The rewritten query. Templates without one keep their original query."),
        }
    ),
}

RUN_QUERY = {
    "name": "run_query",
    "description": prompts.RUN_QUERY,
    "input_schema": _object({"sql": TEXT}),
    "strict": True,
}

PRACTICE_RUN = {
    "name": "practice_run",
    "description": prompts.PRACTICE_RUN,
    "input_schema": _object({k: v for k, v in SUBMISSION.items() if k != "rationale"}),
    "strict": True,
}

SUBMIT_DESIGN = {
    "name": "submit_design",
    "description": prompts.SUBMIT_DESIGN,
    "input_schema": _object(SUBMISSION),
    "strict": True,
}


def tools_for(max_questions: int) -> list[dict[str, Any]]:
    questions = [RUN_QUERY, PRACTICE_RUN] if max_questions > 0 else []
    return [*questions, SUBMIT_DESIGN]
