"""Structured logs that cannot carry personal data by accident.

Request logs record only the method, the route template, the status and the duration.
A filter additionally scrubs anything that looks like an email address, a session token
or a secret from every message, including third-party library output and tracebacks.
"""

import json
import logging
import re
import sys

_PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?i)(dg_session=)[^;\s]+"), r"\1[redacted]"),
    (
        re.compile(r"(?i)\b(password|token|secret|authorization|cookie|master_key)\b(\W{1,4})\S+"),
        r"\1\2[redacted]",
    ),
    # Sign-in details inside any address, such as a database address.
    (re.compile(r"\b([a-z][a-z0-9+]*):" + r"//[^\s/@]+@"), r"\1://[redacted]@"),
]


def redact(value: str) -> str:
    for pattern, replacement in _PATTERNS:
        value = pattern.sub(replacement, value)
    return value


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        for key in ("request_id", "method", "route", "status", "duration_ms"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(payload)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(RedactingFormatter())
    root = logging.getLogger()
    # Replace only our own handler, so repeated start-up never stacks or removes others.
    root.handlers = [
        h for h in root.handlers if not isinstance(h.formatter, RedactingFormatter)
    ] + [handler]
    root.setLevel(level)
    # The access log would record full URLs; our middleware logs the route template instead.
    logging.getLogger("uvicorn.access").disabled = True
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True
