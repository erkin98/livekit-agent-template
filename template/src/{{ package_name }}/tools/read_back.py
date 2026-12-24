import asyncio
import contextlib
import re
from collections.abc import AsyncIterator
from dataclasses import replace

from livekit.agents import AgentSession, RunContext, StopResponse, function_tool
from livekit.agents.voice.transcription.filters import filter_emoji, filter_markdown

from ..agent.state import CallState, Draft, Question
from ..utils.config import lines

# A voice that hangs would block the whole call. A long text gets more time.
PATIENCE = 10.0  # seconds
PER_CHARACTER = 0.12  # seconds; speech needs about 0.07
LONGEST = 500  # characters in one detail; the caller has to hear them all without a break


async def ask(session: AgentSession[CallState], draft: Draft, again: bool = False) -> bool:
    """Say the question. It opens only if the caller heard all of it and didn't object."""
    state = session.userdata
    says = lines()
    saved = state.saved.get(draft.kind)
    kind = f"change_{draft.kind}" if saved and saved.id == draft.id else draft.kind
    text = says["again"] if again else says[kind].format(**draft.fields)
    state.question, state.reading = None, True
    state.objected = state.too_early = False
    handle = session.say(text, allow_interruptions=False)
    try:
        await asyncio.wait_for(handle.wait_for_playout(), PATIENCE + PER_CHARACTER * len(text))
    except TimeoutError:
        handle.interrupt(force=True)
    finally:
        state.reading = False
    if state.objected:
        return False
    # empty when the voice failed, even though handle.interrupted is False
    spoken = handle.chat_items[-1] if handle.chat_items else None
    if spoken is None or spoken.type != "message" or spoken.interrupted:
        with contextlib.suppress(RuntimeError):  # the caller may have hung up
            session.say(says["not_heard"])
        return False
    state.question = Question(draft, spoken.metrics["stopped_speaking_at"], asked_twice=again)
    return True


async def read_back(context: RunContext[CallState], draft: Draft) -> str:
    """Returns text only when the model has to go on."""
    context.userdata.draft = draft
    if not await ask(context.session, draft) and context.userdata.objected:
        if context.speech_handle.interrupted:  # then LiveKit drops what this tool returns
            context.session.generate_reply()
            raise StopResponse()
        return "Not saved. The caller said something else during the read-back: act on it."
    raise StopResponse()


async def is_heard_whole(text: str) -> bool:
    """LiveKit takes markup and emoji out of what it says, but we save what the model wrote."""

    async def whole() -> AsyncIterator[str]:
        yield text

    return text == "".join([part async for part in filter_emoji(filter_markdown(whole()))])


async def offer(
    context: RunContext[CallState], kind: str, fields: dict[str, str], another: bool | None
) -> str:
    """Every ability that saves ends here: check the details, then read them back."""
    if missing := [name for name, value in fields.items() if not any(map(str.isalnum, value))]:
        return f"Not saved. Ask the caller for: {', '.join(missing)}."
    if "phone" in fields and len(re.sub(r"\D", "", fields["phone"])) < 7:
        return "Not saved. Write the whole phone number in digits."
    if max(map(len, fields.values())) > LONGEST:
        return f"Not saved. Make it shorter: at most {LONGEST} characters for each detail."
    if not await is_heard_whole(lines()[kind].format(**fields)):
        return "Not saved. Write the details in plain words, without markup, lists or emoji."
    saved = context.userdata.saved.get(kind)
    if saved and another is None:
        return (
            f"A {kind} was already saved in this call. Call again with another=false to change"
            f" the last one ({', '.join(saved.fields.values())}), or another=true to make a new"
            " one. An earlier one can't be changed in this call: say so."
        )
    draft = Draft(kind, fields)
    if saved and not another:
        draft = replace(draft, id=saved.id)
    return await read_back(context, draft)


@function_tool(name="read_back")
async def repeat(context: RunContext[CallState]) -> str:
    """Read the open draft to the caller again."""
    if context.userdata.draft is None:
        return "There is nothing to read back."
    return await read_back(context, context.userdata.draft)
