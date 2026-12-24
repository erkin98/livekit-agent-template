from livekit.agents import inference

from ..utils.config import LANGUAGE


def build() -> inference.STT:
    # strict: recognise this language only; a hint alone is just a preference
    return inference.STT(
        model="soniox/stt-rt-v6",
        language=LANGUAGE,
        extra_kwargs={"language_hints": [LANGUAGE], "language_hints_strict": True},
    )
