from pathlib import Path

import pytest

from account_research.research import research_account

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "snapshots"
SAMPLE_SNAPSHOTS = ROOT / "snapshots"


@pytest.fixture
def acme():
    return research_account(FIXTURES / "acme-robotics")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Every test runs offline. Opening a socket fails the test."""
    import socket

    def guard(*args, **kwargs):
        raise AssertionError("tests must not open network connections")

    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(socket, "create_connection", guard)
