"""Emit application events to stderr as JSON, using UTC timestamps."""

import json
import logging
from datetime import UTC, datetime


class EventFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps({
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "component": record.name,
            "event": record.getMessage(),
        })


_handler = logging.StreamHandler()
_handler.setFormatter(EventFormatter())


def configure_logging() -> None:
    # Scope our handler to this application. addHandler is idempotent for one handler.
    logger = logging.getLogger("app")
    logger.setLevel(logging.INFO)
    logger.addHandler(_handler)
    logger.propagate = False
