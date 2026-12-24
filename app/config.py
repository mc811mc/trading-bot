"""Read local paper credentials and validate endpoint settings before any SDK call."""

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv.parser import parse_stream

PAPER_BASE_URL = "https://paper-api.alpaca.markets"
_ENDPOINT_NAMES = (
    "APCA_API_BASE_URL", "ALPACA_BASE_URL", "ALPACA_API_BASE_URL", "ALPACA_TRADING_BASE_URL",
)
_PAPER_FLAGS = ("ALPACA_PAPER", "APCA_PAPER")
_logger = logging.getLogger(__name__)


class ConfigError(Exception):
    """A configuration problem that can safely be displayed on the dashboard."""


@dataclass(frozen=True)
class Settings:
    api_key: str = field(repr=False)
    secret_key: str = field(repr=False)


def _validate_paper(source: Mapping[str, str | None]) -> None:
    for name in _ENDPOINT_NAMES:
        if name in source and (source[name] or "").removesuffix("/") != PAPER_BASE_URL:
            raise ConfigError(f"{name} must identify the Alpaca paper endpoint.")
    for name in _PAPER_FLAGS:
        if name in source and (source[name] or "").lower() not in {"true", "1"}:
            raise ConfigError(f"{name} must enable paper mode.")


def load_settings() -> Settings:
    """Read .env from the launch directory. Exported keys take precedence."""
    try:
        return _load_settings()
    except ConfigError:
        _logger.warning("paper_configuration_rejected")
        raise


def read_local_env() -> dict[str, str | None]:
    """Reject ambiguous or malformed entries before choosing a paper endpoint."""
    values = {}
    try:
        with Path(".env").open(encoding="utf-8") as stream:
            for binding in parse_stream(stream):
                if binding.error or binding.key in values:
                    raise ConfigError("The .env file contains a malformed or duplicate setting.")
                if binding.key is not None:
                    values[binding.key] = binding.value
    except FileNotFoundError:
        pass
    except (OSError, UnicodeError):
        raise ConfigError("The local .env file could not be read.") from None
    return values


def _load_settings() -> Settings:
    local = read_local_env()
    # A conflicting live URL in either source must block startup regardless of precedence.
    _validate_paper(local)
    _validate_paper(os.environ)
    values = {**local, **os.environ}

    def credential(name: str) -> str:
        value = (values.get(name) or "").strip()
        if not value or value.startswith("replace_with_") or not all(33 <= ord(c) <= 126 for c in value):
            raise ConfigError(f"Set {name} to your paper credential in .env or the environment.")
        return value

    return Settings(credential("APCA_API_KEY_ID"), credential("APCA_API_SECRET_KEY"))
