from typing import Any

from livekit.agents import llm
from livekit.plugins import anthropic


class Quick(anthropic.LLM):
    """Two things the plugin does not do for this model: switch thinking off, because it costs time,
    and end with the caller. Claude refuses a conversation that ends with its own words, as after
    an objection to a question that the agent then finished."""

    def chat(self, *, chat_ctx: llm.ChatContext, **options: Any) -> Any:
        extra = {"thinking": {"type": "disabled"}, **(options.pop("extra_kwargs", None) or {})}
        turns = [getattr(item, "role", item.type) for item in chat_ctx.items]
        turns = [turn for turn in turns if turn in ("user", "assistant", "function_call_output")]
        if turns[-1:] == ["assistant"]:
            chat_ctx = chat_ctx.copy()
            chat_ctx.add_message(role="user", content="(Answer what I said before that.)")
        return super().chat(chat_ctx=chat_ctx, extra_kwargs=extra, **options)


def build() -> anthropic.LLM:
    # one tool at a time, so the model never speaks right after a read-back
    return Quick(model="claude-haiku-5-5", parallel_tool_calls=False)
