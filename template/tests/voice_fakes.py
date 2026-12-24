"""A scripted speech recogniser and a fake voice, so that whole calls run without a key."""

import array
import asyncio
import time

from livekit import rtc
from livekit.agents import APIError, LanguageCode, stt, tts
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from livekit.agents.voice import io


class FakeSTT(stt.STT):
    """What the caller says. A test hands words straight over, or a Mic sends them as sound."""

    def __init__(self) -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=False))
        self.events: asyncio.Queue[stt.SpeechEvent] = asyncio.Queue()
        self.spoken: list[str] = []  # what the Mic was given

    async def _recognize_impl(self, *args, **kwargs):
        raise NotImplementedError

    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        return _Ear(stt=self, conn_options=conn_options)

    def starts(self) -> None:
        self.events.put_nowait(stt.SpeechEvent(type=stt.SpeechEventType.START_OF_SPEECH))

    def finishes(self, text: str) -> None:
        data = stt.SpeechData(language=LanguageCode("en"), text=text)  # never read
        final = stt.SpeechEventType.FINAL_TRANSCRIPT
        self.events.put_nowait(stt.SpeechEvent(type=final, alternatives=[data]))
        self.events.put_nowait(stt.SpeechEvent(type=stt.SpeechEventType.END_OF_SPEECH))

    def says(self, text: str) -> None:
        self.starts()
        self.finishes(text)


class _Ear(stt.RecognizeStream):
    _stt: FakeSTT

    async def _run(self) -> None:
        async def from_sound() -> None:
            async for frame in self._input_ch:
                if isinstance(frame, rtc.AudioFrame) and (mark := frame.data[0]):
                    self._stt.says(self._stt.spoken[mark - 1])

        async def from_queue() -> None:
            while True:
                self._event_ch.send_nowait(await self._stt.events.get())

        await asyncio.gather(from_sound(), from_queue())


class Mic(io.AudioInput):
    """For session.input.audio: silence every 20 ms, and one marked frame for each sentence.
    A frame that LiveKit throws away never reaches the recogniser."""

    def __init__(self, ear: FakeSTT) -> None:
        super().__init__(label="mic")
        self.ear = ear
        self._marks: asyncio.Queue[int] = asyncio.Queue()

    def says(self, text: str) -> None:
        self.ear.spoken.append(text)
        self._marks.put_nowait(len(self.ear.spoken))

    async def __anext__(self) -> rtc.AudioFrame:
        try:
            mark = self._marks.get_nowait()
        except asyncio.QueueEmpty:
            await asyncio.sleep(0.02)
            mark = 0
        samples = array.array("h", [mark] + [0] * 479)
        return rtc.AudioFrame(samples.tobytes(), 24000, 1, 480)


class FakeSpeaker(io.AudioOutput):
    """'Plays' audio by sleeping for its length."""

    def __init__(self) -> None:
        caps = io.AudioOutputCapabilities(pause=False)
        super().__init__(label="fake", capabilities=caps, sample_rate=24000)
        self._seconds = 0.0
        self._playing: asyncio.Task[None] | None = None

    async def capture_frame(self, frame):
        await super().capture_frame(frame)
        if not self._seconds:
            self.on_playback_started(created_at=time.time())
        self._seconds += frame.duration

    def flush(self):
        super().flush()
        if self._seconds:
            self._playing = asyncio.create_task(self._play(self._seconds))
            self._seconds = 0.0

    async def _play(self, seconds):
        await asyncio.sleep(seconds)
        self._playing = None
        self.on_playback_finished(playback_position=seconds, interrupted=False)

    def clear_buffer(self):
        if self._playing:
            self._playing.cancel()
            self._playing = None
            self.on_playback_finished(playback_position=0.0, interrupted=True)


class FakeTTS(tts.TTS):
    """Speaks every sentence for `seconds`. A sentence with one of the `broken` words fails,
    one with a `hangs` word never ends."""

    def __init__(
        self, seconds: float = 0.05, broken: tuple[str, ...] = (), hangs: tuple[str, ...] = ()
    ) -> None:
        caps = tts.TTSCapabilities(streaming=False)
        super().__init__(capabilities=caps, sample_rate=24000, num_channels=1)
        self.seconds, self.broken, self.hangs = seconds, broken, hangs
        self.said: list[str] = []

    def synthesize(self, text, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        self.said.append(text)
        return _Audio(tts=self, input_text=text, conn_options=conn_options)


class _Audio(tts.ChunkedStream):
    _tts: FakeTTS

    async def _run(self, output_emitter):
        if any(word in self.input_text for word in self._tts.hangs):
            await asyncio.sleep(3600)
        output_emitter.initialize(
            request_id="fake", sample_rate=24000, num_channels=1, mime_type="audio/pcm"
        )
        output_emitter.push(b"\x00\x00" * int(24000 * self._tts.seconds))
        output_emitter.flush()
        if any(word in self.input_text for word in self._tts.broken):
            raise APIError("the voice service failed", retryable=False)
