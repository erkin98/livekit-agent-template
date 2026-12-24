import json
from typing import Any

from livekit.agents import llm
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS


class FakeLLM(llm.LLM):
    """Gives scripted replies in order: a string, (tool, arguments), a list of those,
    or an error to raise."""

    def __init__(self, *replies: Any) -> None:
        super().__init__()
        self.replies = list(replies)
        self.asked: list[str] = []  # everything the model was given, once per call

    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **kwargs):
        seen = [
            getattr(item, "text_content", None) or getattr(item, "output", "")
            for item in chat_ctx.items
        ]
        self.asked.append("\n".join(seen))
        return _Stream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


class _Stream(llm.LLMStream):
    async def _run(self) -> None:
        fake: Any = self._llm
        reply = fake.replies.pop(0) if fake.replies else "OK."
        if isinstance(reply, Exception):
            raise reply
        for n, part in enumerate(reply if isinstance(reply, list) else [reply]):
            call_id = f"call_{len(fake.asked)}_{n}"
            if isinstance(part, str):
                delta = llm.ChoiceDelta(role="assistant", content=part)
            else:
                name, args = part
                call = llm.FunctionToolCall(name=name, arguments=json.dumps(args), call_id=call_id)
                delta = llm.ChoiceDelta(role="assistant", tool_calls=[call])
            self._event_ch.send_nowait(llm.ChatChunk(id=call_id, delta=delta))
