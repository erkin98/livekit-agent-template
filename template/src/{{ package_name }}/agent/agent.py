import asyncio
import contextlib
import logging
from collections.abc import AsyncIterable, AsyncIterator
from importlib import import_module
from typing import Any

from livekit import rtc
from livekit.agents import (
    Agent,
    ConversationItemAddedEvent,
    ErrorEvent,
    ModelSettings,
    StopResponse,
    llm,
)

from ..storage.store import AlreadyBooked, Store
from ..tools.read_back import ask, repeat
from ..utils.config import ABILITIES, is_agreement, lines, system_prompt
from .save_rule import judge
from .state import CallState, Draft, Question

logger = logging.getLogger(__name__)

# The read-back can't be interrupted, but LiveKit must still pass on what the caller says.
TURN_HANDLING: Any = {"interruption": {"discard_audio_if_uninterruptible": False}}


class VoiceAgent(Agent):
    def __init__(self, state: CallState, store: Store) -> None:
        abilities = [import_module(f"..tools.{a}", __package__).tool for a in ABILITIES]
        super().__init__(instructions=system_prompt(), tools=[repeat, *abilities])
        self.state = state
        self.store = store
        self._asking: asyncio.Task[None] | None = None

    async def on_enter(self) -> None:
        self.session.on("conversation_item_added", self._heard_over_read_back)
        self.session.on("error", self._model_failed)
        self.session.say(lines()["greeting"])

    def _heard_over_read_back(self, event: ConversationItemAddedEvent) -> None:
        """LiveKit skips on_user_turn_completed for words said over the second question."""
        item = event.item
        if self.state.reading and isinstance(item, llm.ChatMessage) and item.role == "user":
            said = item.text_content or ""
            agreed = is_agreement(said)
            self.state.objected |= not agreed
            self.state.too_early |= agreed

    def _model_failed(self, event: ErrorEvent) -> None:
        """LiveKit has tried again and given up. Without this line the caller hears nothing."""
        if isinstance(event.error, llm.LLMError) and not event.error.recoverable:
            with contextlib.suppress(RuntimeError):  # the caller may have hung up
                self.session.say(lines()["failed"])

    async def tts_node(
        self, text: AsyncIterable[str], model_settings: ModelSettings
    ) -> AsyncIterator[rtc.AudioFrame]:
        self.state.question = None  # whatever the agent says next, a yes answers that
        async for frame in Agent.default.tts_node(self, text, model_settings):
            yield frame

    async def on_user_turn_completed(
        self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage
    ) -> None:
        question, self.state.question = self.state.question, None
        agreed = is_agreement(new_message.text_content or "")
        verdict = judge(question, agreed, new_message.metrics.get("started_speaking_at"))
        if question is None or verdict == "to the model":
            return
        if verdict == "ask again":
            # its own task: waiting for a sentence in here would block the caller's next turn
            self._asking = asyncio.create_task(self._ask_again(question.draft))
        else:
            self._save(question)
        raise StopResponse()

    async def _ask_again(self, draft: Draft) -> None:
        while (opened := await ask(self.session, draft, again=True)) and self.state.too_early:
            pass  # a yes over the question gets no turn, so without this nobody would speak
        if not opened and self.state.objected:
            self.session.generate_reply()  # the model got no turn for words said over a question

    def _save(self, question: Question) -> None:
        says = lines()
        try:
            self.store.save(question.draft)
        except AlreadyBooked:
            self.session.say(says["already"])
            return
        except Exception as error:
            logger.error("saving failed: %s", type(error).__name__)
            self.session.say(says["not_saved"])
            return
        self.state.saved[question.draft.kind] = question.draft
        self.state.draft = None
        self.session.say(says["saved"])
