import json
import logging
from datetime import UTC, datetime

import pytest

from app.config import PAPER_BASE_URL, ConfigError, load_settings
from app.logging_setup import EventFormatter


@pytest.fixture(autouse=True)
def clean_config(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in ("ALPACA_BASE_URL", "ALPACA_API_BASE_URL", "ALPACA_TRADING_BASE_URL", "APCA_API_BASE_URL",
                 "APCA_PAPER", "ALPACA_PAPER", "APCA_API_KEY_ID", "APCA_API_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_missing_and_placeholder_keys_are_rejected(monkeypatch):
    with pytest.raises(ConfigError, match="APCA_API_KEY_ID"):
        load_settings()
    monkeypatch.setenv("APCA_API_KEY_ID", "fixture-key")
    monkeypatch.setenv("APCA_API_SECRET_KEY", "replace_with_paper_secret")
    with pytest.raises(ConfigError, match="APCA_API_SECRET_KEY"):
        load_settings()


def test_local_credentials_and_environment_precedence(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text(
        "APCA_API_KEY_ID=file-key\nAPCA_API_SECRET_KEY=file-secret\n"
        f"APCA_API_BASE_URL={PAPER_BASE_URL}/\n"
    )
    monkeypatch.setenv("APCA_API_KEY_ID", "env-key")
    settings = load_settings()
    assert settings.api_key == "env-key"
    assert settings.secret_key == "file-secret"
    assert "env-key" not in repr(settings)
    assert "file-secret" not in repr(settings)


@pytest.mark.parametrize("url", [
    "https://api.alpaca.markets", "", f"{PAPER_BASE_URL}.example.org",
    f"{PAPER_BASE_URL}/v2", "http://paper-api.alpaca.markets",
    "https://fixture-secret@paper-api.alpaca.markets",
])
def test_invalid_endpoint_fails_closed_without_echoing_url(monkeypatch, url, caplog):
    monkeypatch.setenv("APCA_API_BASE_URL", url)
    with pytest.raises(ConfigError, match="paper endpoint") as error:
        load_settings()
    assert "fixture-secret" not in str(error.value) + caplog.text


def test_environment_cannot_mask_unsafe_file_endpoint(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("APCA_API_BASE_URL=https://api.alpaca.markets\n")
    monkeypatch.setenv("APCA_API_BASE_URL", PAPER_BASE_URL)
    with pytest.raises(ConfigError, match="paper endpoint"):
        load_settings()


@pytest.mark.parametrize("name,value", [
    ("ALPACA_BASE_URL", "https://api.alpaca.markets"),
    ("ALPACA_API_BASE_URL", "https://api.alpaca.markets"),
    ("ALPACA_TRADING_BASE_URL", "https://api.alpaca.markets"),
    ("ALPACA_PAPER", "false"), ("APCA_PAPER", "0"),
])
def test_conflicting_alias_is_rejected(monkeypatch, name, value):
    monkeypatch.setenv("APCA_API_BASE_URL", PAPER_BASE_URL)
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigError, match=name):
        load_settings()


def test_structured_event_has_utc_timestamp():
    record = logging.LogRecord("app.config", logging.WARNING, "", 1,
                               "paper_configuration_rejected", (), None)
    payload = json.loads(EventFormatter().format(record))
    assert datetime.fromisoformat(payload.pop("timestamp")).tzinfo == UTC
    assert payload == {
        "level": "WARNING", "component": "app.config", "event": "paper_configuration_rejected",
    }


@pytest.mark.parametrize("bad_line", [
    "APCA_API_BASE_URL=https://api.alpaca.markets\nAPCA_API_BASE_URL=" + PAPER_BASE_URL,
    'APCA_API_BASE_URL="unterminated-fixture-secret',
])
def test_ambiguous_local_configuration_fails_closed(tmp_path, bad_line):
    (tmp_path / ".env").write_text(bad_line)
    with pytest.raises(ConfigError, match="malformed or duplicate") as error:
        load_settings()
    assert "fixture-secret" not in str(error.value)


def test_invalid_header_credential_rejected(monkeypatch):
    monkeypatch.setenv("APCA_API_KEY_ID", "fixture\x01key")
    with pytest.raises(ConfigError, match="APCA_API_KEY_ID"):
        load_settings()
