"""Fills in the first message with the workload's tables, queries and example values."""

from string import Template as TextTemplate

from bespoke_schema.model.workload import Binding, Template, Workload
from bespoke_schema.propose.llm import prompts


def opening_message(
    workload: Workload,
    base_bytes: int,
    storage_limit: float,
    max_questions: int,
    clickhouse_version: str,
    in_a_shell: bool = False,
) -> str:
    tables = "\n\n".join(
        f"CREATE TABLE {name} {table.create_body.strip()}"
        for name, table in workload.base_tables.items()
    )
    task = prompts.TASK if max_questions > 0 else prompts.TASK_WITHOUT_QUESTIONS
    if in_a_shell:
        task = fill_in(
            prompts.TASK_IN_A_SHELL,
            run_query=prompts.RUN_QUERY,
            practice_run=prompts.PRACTICE_RUN.replace("submit_design", "`design.json`"),
            max_questions="$max_questions",
        )
    return fill_in(
        prompts.OPENING_MESSAGE,
        clickhouse_version=clickhouse_version,
        tables=tables,
        templates="\n\n".join(_describe_template(t) for t in workload.templates.values()),
        base_bytes=f"{base_bytes:,}",
        storage_limit=f"{storage_limit:g}",
        limit_bytes=f"{round(storage_limit * base_bytes):,}",
        addition_bytes=f"{round((storage_limit - 1) * base_bytes):,}",
        task=fill_in(task, max_questions=max_questions),
    )


EXAMPLES_SHOWN = 6


def fill_in(text: str, **values: object) -> str:
    """Replace each $placeholder. Raises KeyError if one has no value."""
    return TextTemplate(text).substitute(values)


def _describe_template(template: Template) -> str:
    return fill_in(
        prompts.QUERY_DESCRIPTION,
        name=template.name,
        weight=f"{template.weight:g}",
        sql=without_comments(template.sql),
        # Never the values that are timed: a design could store the answers for exactly those.
        examples="\n".join(
            f"- {_describe_binding(b)}" for b in template.bindings["practice"][:EXAMPLES_SHOWN]
        ),
    )


def _describe_binding(binding: Binding) -> str:
    return ", ".join(f"{name} = {value}" for name, value in binding.items())


def without_comments(sql: str) -> str:
    """Remove comment lines. Ours say how hard each query is, which would give away a hint."""
    return "\n".join(line for line in sql.strip().splitlines() if not line.startswith("--"))
