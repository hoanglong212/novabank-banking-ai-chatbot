import pytest

from tests.conftest import alice, client, explicit_local_test_configuration  # noqa: F401


@pytest.fixture(autouse=True)
def deterministic_bank(monkeypatch):
    monkeypatch.setenv('BILL_INTENT_MODE', 'm1')
    monkeypatch.setenv('LAYER0_P1_MODE', 'off')
    monkeypatch.setenv('LLM_PROVIDER', 'mock')
