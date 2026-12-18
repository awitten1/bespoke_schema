"""Sends messages to Claude and adds up the cost. This is the only file that calls the API."""

from typing import Any

import anthropic
from anthropic.types import Message, Usage

from bespoke_schema.config import LlmConfig, TokenPrices


class Claude:
    def __init__(self, settings: LlmConfig, client: anthropic.Anthropic | None = None):
        """Without a `client`, credentials come from the environment, as usual for the SDK."""
        if settings.model not in settings.prices:
            raise ValueError(f"Add prices for {settings.model} to the config, to limit spending.")
        self._settings = settings
        self._prices = settings.prices[settings.model]
        self._client = client or anthropic.Anthropic()
        self.dollars = 0.0

    def reply(
        self, system: str, tools: list[dict[str, Any]], messages: list[dict[str, Any]]
    ) -> Message:
        # Streaming avoids connection timeouts on long replies. Caching makes each turn pay full
        # price only for what is new.
        with self._client.messages.stream(
            model=self._settings.model,
            max_tokens=self._settings.max_output_tokens,
            system=system,
            tools=tools,
            messages=messages,
            thinking={"type": "adaptive", "display": "summarized"},
            output_config={"effort": self._settings.effort},
            cache_control={"type": "ephemeral"},
        ) as stream:
            message = stream.get_final_message()
        self.dollars += dollars_for(message.usage, self._prices)
        return message


def dollars_for(usage: Usage, prices: TokenPrices) -> float:
    written = usage.cache_creation_input_tokens or 0
    read = usage.cache_read_input_tokens or 0
    dollars = (
        usage.input_tokens * prices.input
        + written * prices.cache_write
        + read * prices.cache_read
        + usage.output_tokens * prices.output
    ) / 1_000_000
    prompt_tokens = usage.input_tokens + written + read
    is_long = prices.long_prompt_tokens and prompt_tokens > prices.long_prompt_tokens
    return dollars * prices.long_prompt_multiplier if is_long else dollars
