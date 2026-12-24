"""Decides whether what the caller said saves the draft. Knows nothing about LiveKit."""

import re
import unicodedata
from typing import Literal

from .state import Question


def is_yes(text: str, yes: frozenset[str], courtesy: frozenset[str]) -> bool:
    """Only agreement, with or without courtesy. "yes, but at eight" is not a yes.

    An entry may be a phrase. So "thank you" is courtesy, but the "you" in "you sure" is not."""
    # Greek asks with ";", Arabic, Chinese and others have a question mark of their own
    if ";" in text or any("QUESTION MARK" in unicodedata.name(c, "") for c in text):
        return False
    words = re.findall(r"[\w'’]+", text.replace("İ", "i").replace("’", "'").casefold())
    rest, agreed = f" {' '.join(words)} ", False
    for entry in sorted(yes | courtesy, key=len, reverse=True):
        while f" {entry} " in rest:
            rest = rest.replace(f" {entry} ", " ", 1)
            agreed |= entry in yes
    return agreed and not rest.strip()


def judge(
    question: Question | None, agreed: bool, began: float | None
) -> Literal["save", "ask again", "to the model"]:
    if question is None or not agreed:
        return "to the model"
    if began is None:  # can't tell what the yes answers, so ask once more
        return "save" if question.asked_twice else "ask again"
    return "save" if began >= question.asked_at else "ask again"
