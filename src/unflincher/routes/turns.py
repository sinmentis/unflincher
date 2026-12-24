"""The one place a user's Conversation turn is validated and stored, shared by entry threads and
general Conversations."""
from typing import Annotated

from pydantic import AfterValidator, BaseModel


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be blank")
    return value


NonBlankText = Annotated[str, AfterValidator(_not_blank)]


class MessageRequest(BaseModel):
    message: NonBlankText


def split_unanswered_turn(rows, message: str) -> tuple[list[dict], bool]:
    """Return (history to send, whether `message` is already stored as the thread's last turn).

    The user turn is stored before the model replies, so a failed reply leaves it unanswered.
    Resending the same text must continue that turn: storing it again would show it twice and put
    the duplicate into every later prompt. Callers hold the thread's lease, so nothing can answer
    the turn in between."""
    history = [{"role": r["role"], "content": r["content"]} for r in rows]
    if history and history[-1] == {"role": "user", "content": message}:
        return history[:-1], True
    return history, False
