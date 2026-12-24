from dataclasses import dataclass, field
from uuid import uuid4


@dataclass(frozen=True)
class Draft:
    """What the caller wants saved. A change makes a new one, so a copy stays as it was read."""

    kind: str
    fields: dict[str, str]
    id: str = field(default_factory=lambda: uuid4().hex)


@dataclass(frozen=True)
class Question:
    draft: Draft
    asked_at: float  # when the question had been spoken to its end
    asked_twice: bool = False


@dataclass
class CallState:
    draft: Draft | None = None
    question: Question | None = None  # open only between a finished read-back and the answer
    reading: bool = False
    objected: bool = False  # the caller said something other than yes over the read-back
    too_early: bool = False  # the caller said yes before the question had ended
    saved: dict[str, Draft] = field(default_factory=dict)  # the last of each kind, to correct it
