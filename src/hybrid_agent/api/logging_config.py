"""JSON logging with a request id threaded through.

One rule matters more than the format: answer text and retrieved content
are never logged. In a payments deployment those could carry sensitive
material, and logs are the least protected place data comes to rest. Log
the shape of a request -- route, timings, counts, flags -- not its content.
"""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get(),
            "message": record.getMessage(),
        }
        if hasattr(record, "extra_fields"):
            payload.update(record.extra_fields)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

    # These log every outbound API call at INFO, including URLs. Silenced
    # by prefix rather than by exact name: LangChain's client registers as
    # "httpx2", which an exact-match list missed.
    noisy_prefixes = ("httpx", "httpcore", "openai", "langchain", "langsmith")
    for name in list(logging.root.manager.loggerDict):
        if name.startswith(noisy_prefixes):
            logging.getLogger(name).setLevel(logging.WARNING)

    # Also catch loggers created after configuration.
    class _SilenceNoisy(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:
            if record.name.startswith(noisy_prefixes):
                return record.levelno >= logging.WARNING
            return True

    handler.addFilter(_SilenceNoisy())


def log_event(logger: logging.Logger, message: str, **fields) -> None:
    """Log a message with structured fields attached."""
    logger.info(message, extra={"extra_fields": fields})
