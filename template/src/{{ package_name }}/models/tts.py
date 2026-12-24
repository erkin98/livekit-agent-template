from livekit.agents import inference

from ..utils.config import LANGUAGE, VOICE


def build() -> inference.TTS:
    return inference.TTS(model="fishaudio/s3-pro", voice=VOICE, language=LANGUAGE)
