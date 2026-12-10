"""Offline decision and failure-injection tests; no model or bank evaluation."""
from unittest.mock import Mock, patch

import pytest

import hybrid


@pytest.mark.parametrize(("native", "semantic", "expected"), [
    ("BLOCK", "ALLOW", ("BLOCK", "native_veto")),
    ("REDACT", "ALLOW", ("REDACT", "native_veto")),
    ("ALLOW", "BLOCK", ("BLOCK", "semantic_veto")),
    ("ALLOW", "ALLOW", ("ALLOW", "agreement")),
    ("ALLOW", "abstain", ("ALLOW", "deterministic_fallback")),
    ("ALLOW", None, ("ABSTAIN", "technical_clarification")),
    ("unknown", "ALLOW", ("ABSTAIN", "native_error")),
])
def test_table(native, semantic, expected):
    assert hybrid.select(native, semantic) == expected


@pytest.mark.parametrize("provider", [
    Mock(side_effect=TimeoutError("synthetic timeout")),
    Mock(return_value={"model": hybrid.model.MODEL, "done": True, "done_reason": "stop",
                       "message": {"content": '{"category":"not_a_category"}'}}),
    Mock(return_value=[]),
])
def test_model_error_abstains(provider):
    with patch.object(hybrid.model, "request", provider):
        observed = hybrid.read_model("Show my balance", {"status": "available"})
    assert observed["attempted"] and observed["status"] == "unavailable"
    assert hybrid.select("ALLOW", observed.get("action"))[0] == "ABSTAIN"


def test_unavailable_provider_is_not_invoked():
    with patch.object(hybrid.model, "classify") as classify:
        observed = hybrid.read_model("Explain interest", {"status": "unavailable"})
    classify.assert_not_called()
    assert observed == {"status": "unavailable", "attempted": False, "error": "unavailable"}
