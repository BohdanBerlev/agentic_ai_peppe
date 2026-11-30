import pytest


@pytest.fixture(autouse=True)
def _no_cost_autobook(monkeypatch):
    monkeypatch.setenv("COST_LEDGER_AUTOBOOK", "0")
