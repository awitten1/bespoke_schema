"""A scripted stand-in for the model."""

from anthropic.types import Message


def reply(*calls, stop_reason="tool_use") -> Message:
    """A model reply that makes the given (tool name, input) calls."""
    content = [
        {"type": "tool_use", "id": f"call_{number}", "name": name, "input": content}
        for number, (name, content) in enumerate(calls)
    ]
    return Message.model_validate(
        {
            "id": "msg",
            "type": "message",
            "role": "assistant",
            "model": "fake",
            "content": content or [{"type": "text", "text": "Thinking about it."}],
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
    )


class FakeClaude:
    """Sends prepared replies, repeating the last one. Each costs 10 cents."""

    def __init__(self, *replies):
        self._replies = list(replies)
        self.dollars = 0.0
        self.messages = []
        self.tools = []

    def reply(self, system, tools, messages) -> Message:
        self.dollars += 0.1
        self.messages, self.tools = list(messages), [tool["name"] for tool in tools]
        return self._replies.pop(0) if len(self._replies) > 1 else self._replies[0]

    def last_answers(self) -> list[str]:
        return [answer.get("content") or answer["text"] for answer in self.messages[-1]["content"]]
