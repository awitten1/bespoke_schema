#!/usr/bin/env python3
"""Turns a run's transcript.jsonl into a Markdown file that is pleasant to read.

    python3 scripts/read_transcript.py runs/<run>            # writes runs/<run>/transcript.md
    python3 scripts/read_transcript.py runs/<run> --full     # does not shorten long tool results

The thinking shown is the summary the API returns. The model's raw reasoning is never available.
"""

import argparse
import json
from pathlib import Path

RESULT_LINES = 40  # lines of a tool result to keep, unless --full is given


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path, help="a run folder, or a transcript.jsonl file")
    parser.add_argument("--full", action="store_true", help="keep long tool results whole")
    arguments = parser.parse_args()

    source = arguments.run / "transcript.jsonl" if arguments.run.is_dir() else arguments.run
    events = [json.loads(line) for line in source.read_text().splitlines() if line.strip()]
    target = source.with_suffix(".md")
    target.write_text("\n".join(render(events, arguments.full)) + "\n")
    print(f"Wrote {target}")


def render(events: list[dict], full: bool) -> list[str]:
    lines = ["# Transcript", ""]
    reply = 0
    for event in events:
        match event["event"]:
            case "start":
                lines += ["## Settings", "", code(json.dumps(event["settings"], indent=2), "json")]
                lines += ["## System prompt", "", event["system"], ""]
                tools = ", ".join(f"`{tool['name']}`" for tool in event["tools"])
                lines += [f"Tools: {tools}", ""]
            case "user":
                lines += render_user(event["content"], full)
            case "assistant":
                reply += 1
                lines += render_reply(event, reply)
            case "end":
                lines += ["## End", ""]
                lines += [f"- {name}: {value}" for name, value in event.items() if name != "event"]
    return lines


def render_user(content: str | list[dict], full: bool) -> list[str]:
    if isinstance(content, str):
        return ["## Opening message", "", content, ""]
    lines = []
    for block in content:
        if block["type"] == "tool_result":
            text = (
                block["content"]
                if isinstance(block["content"], str)
                else json.dumps(block["content"])
            )
            lines += ["**Result**", "", code(text if full else shortened(text))]
        else:
            lines += [block.get("text", json.dumps(block)), ""]
    return lines


def render_reply(event: dict, number: int) -> list[str]:
    tokens = event.get("usage", {}).get("output_tokens", "?")
    lines = [
        f"## Reply {number}",
        "",
        f"*{tokens} output tokens, stopped for: {event.get('stop_reason')}*",
        "",
    ]
    for block in event["content"]:
        match block["type"]:
            case "thinking":
                thinking = block.get("thinking", "").strip() or "(no summary returned)"
                lines += ["**Thinking (summary)**", ""]
                lines += [f"> {line}" if line else ">" for line in thinking.splitlines()] + [""]
            case "text":
                lines += [block["text"], ""]
            case "tool_use":
                lines += render_tool_call(block["name"], block["input"])
    return lines


def render_tool_call(name: str, arguments: dict) -> list[str]:
    if name == "run_query":
        return ["**Query**", "", code(arguments.get("sql", ""), "sql")]
    lines = [f"**{name}**", ""]
    if arguments.get("rationale"):
        lines += [arguments["rationale"], ""]
    for table in arguments.get("tables", []):
        lines += [f"Table `{table['name']}`", ""]
        lines += [code(f"CREATE TABLE {table['name']} {table['create_body']}", "sql")]
        lines += [code(f"INSERT INTO {table['name']}\n{table['populate_sql']}", "sql")]
    for kind in ("projections", "skip_indexes"):
        for structure in arguments.get(kind, []):
            lines += [f"{kind}: `{json.dumps(structure)}`", ""]
    for query in arguments.get("queries", []):
        lines += [f"Query `{query['template']}`", "", code(query["sql"], "sql")]
    return lines


def shortened(text: str) -> str:
    lines = text.splitlines()
    if len(lines) <= RESULT_LINES:
        return text
    hidden = len(lines) - RESULT_LINES
    # The last lines say how much was read and how many questions are left, so keep them.
    return "\n".join([*lines[: RESULT_LINES - 4], f"... ({hidden} lines left out)", *lines[-4:]])


def code(text: str, language: str = "") -> str:
    fence = "````" if "```" in text else "```"
    return f"{fence}{language}\n{text.rstrip()}\n{fence}\n"


if __name__ == "__main__":
    main()
