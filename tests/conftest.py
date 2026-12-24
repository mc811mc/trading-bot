"""Keep every test offline, including a test that forgets to mock the broker."""

import socket

import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def reject_connection(*args, **kwargs):
        pytest.fail("Network connections are disabled in the test suite.")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    monkeypatch.setattr(socket.socket, "connect_ex", reject_connection)
    monkeypatch.setattr(socket, "getaddrinfo", reject_connection)
