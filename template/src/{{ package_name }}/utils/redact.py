"""Keeps names, numbers and what was said out of the logs."""

import logging
import re
import traceback

PHONE = re.compile(r"\+?\d(?:[\s()./_,\u2010-\u2015-]*\d){5,}")


class Redact(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        for key in list(record.__dict__):
            if "pii" in key.split("."):  # how LiveKit marks private fields
                del record.__dict__[key]
        if record.exc_info and record.exc_info[0]:
            kind, _, trace = record.exc_info  # the error's own text may quote the caller
            record.exc_text = "".join(traceback.format_tb(trace)) + kind.__name__
            record.exc_info = None
        try:
            message = record.getMessage()
        except Exception:  # outside Python's own protection this would reach the code that logs
            message = f"a log line of {record.name} could not be put together"
        if record.name == "asyncio":
            # its reports quote the task or the call, and with it the error's words
            message = message.partition("\n")[0].partition("(")[0]
        record.msg, record.args = PHONE.sub("<number>", message), None
        return True


def install() -> None:
    """On the root handlers: a filter on the root logger would miss LiveKit's records.
    Safe to call twice."""
    for handler in logging.getLogger().handlers:
        if not any(isinstance(f, Redact) for f in handler.filters):
            handler.addFilter(Redact())
