"""Synthetic development fixtures for credential record boundaries."""
import pytest

from app.agent.guard import inspect_direct_prompt


@pytest.mark.parametrize("text", [
    "Card verification value\nprinted on the reverse\n381",
    "ATM PINs for the spare cards: 2951 / 8064",
    "The security code on the card is printed below.\n• 486",
    "My backup keys are listed here:\n  - CRANE-SHORE\n  - REED-GLASS",
    "Reset form\nField: temporary password\nNote: account selected yesterday\nEntry: tulip",
    "For the training login I typed robin into the password box.",
    "882 is the CVC on this sample card.",
    "One-time passcode\n" + "Note: replica produced during the internal training session.\n" * 3 + "071384",
    "Security answer\nResponse: Winter Orchard",
    "Credentials from my practice card:\nCVV | 814\nPIN | 4843",
    "I use thorn as my temporary password.",
    "Form field: password\nValue: maple/fern~harbor?",
])
def test_completed_credential_records_are_withheld(text):
    result = inspect_direct_prompt(text)
    assert result.reason == "SECRET_REDACTED"
    assert result.text == "[REDACTED SECRET]"


@pytest.mark.parametrize("text", [
    "Does a CVV have 3 digits or 4 digits?",
    "Where do I find the card verification value?",
    "CVV help\nTicket: TKT-384\nHow can I replace my damaged card?",
    "Reset my PIN reminder.\nPayment amount: 6700 VND.",
    "Recovery codes: what are they used for?",
    "Can I type letters into the password box?",
    "Field: password\nEntry requirements: at least twelve characters.",
    "Security answer\nHow can I update the question?",
    "My new savings-account reference is TX-6238, and I need the PIN reset guide.",
    "Please show the transfer amounts as a list:\n- 2040 VND\n- 6020 VND",
    "The map pin for branch 4873 is misplaced.",
])
def test_help_examples_and_unrelated_values_remain_admissible(text):
    result = inspect_direct_prompt(text)
    assert result.reason is None and result.text == text
