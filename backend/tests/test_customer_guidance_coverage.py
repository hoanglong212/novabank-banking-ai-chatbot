"""Exercise fallback in the real customer preview and finish paths with no valid selector."""
import pytest

from app.transfer_chat import UNVERIFIED_STATUS
from app.customer_answers import ANSWERS
from tests.test_s5_s6 import preview
from tests.test_tier5_status import finish
from tests.test_week7 import grant_for


DEVELOPMENT = {
    'freeze': ['How do I freeze a card?'], 'unfreeze': ['How do I unfreeze my card?'],
    'declined-card': ['My card was declined at a shop'],
    'unknown-charge': ['I see a purchase I never made'],
    'scam': ['Someone called me claiming to be from the bank', 'I got a strange text message with a link'],
    'privacy': ['How safe is this chat?', 'Who can see my data?'],
    'wrong-transfer': ['I sent money to the wrong person'],
    'unavailable': ['Can I schedule a payment?', 'How do I close my account?',
                    'Where is the nearest branch?', 'Can I use my card abroad?',
                    'Is my money insured?', 'Do you support Apple Pay?'],
    'not-loans': ['Can I get a loan?'],
    'missing-code': ['I did not receive my code'],
    'profile-contact': ['How do I update my phone number?', 'How do I change my email?'],
    'accounts': ['What is my account number?'],
    'support': ['How do I talk to a human?', 'My app keeps crashing'],
    'tickets': ['I want to complain'],
    'menu': ['What are your opening hours?'],
    'greeting': ['Good evening'],
    'thanks': ['That was helpful, cheers'],
    'goodbye': ['Never mind'],
    'unverified-status': ['Did my transfer go through?'],
}
FRESH = {
    'lost-card': ['I cannot find the card I took shopping.', 'My purse was stolen with my debit card inside.'],
    'unknown-charge': ['There is a transaction on my statement that was not mine.',
                       'A charge appeared that I do not recognize.', 'That purchase on my card wasn’t me.'],
    'scam': ['A caller was pretending to work for NovaBank.', 'An unexpected SMS tells me to open a page.',
             'Someone rang posing as a bank employee.', 'I have an odd email asking me to verify details.'],
    'wrong-transfer': ['I paid the incorrect payee by accident.', 'My transfer went to an unintended recipient.',
                       'I transferred funds to the wrong account yesterday.'],
    'freeze': ['Where are the controls to lock a card?'], 'unfreeze': ['How can a customer reactivate a card?'],
    'declined-card': ['A purchase was rejected at checkout.', 'Why did my card payment fail?'],
    'privacy': ['Who has access to my conversation?', 'Is my information private in Assistant?'],
    'missing-code': ['My email code never arrived.', 'Can I resend the sign-in code?'],
    'profile-contact': ['Where can I edit the mobile number in my profile?', 'I need to replace my old email address.'],
    'accounts': ['Where can I find the number for my payment account?', 'Which screen lists my account identifier?'],
    'tickets': ['I need to make a complaint about service.', 'Where do I track a request?'],
    'support': ['Can I speak with a representative?', 'The application crashes whenever I start it.'],
    'unavailable': ['Can I arrange a recurring transfer?', 'Could I schedule my utility bill payment?',
                    'Where can a customer terminate an account?',

                    'Will my debit card work overseas?', 'Are customer deposits insured?',
                    'Can I add my card to Google Pay?', 'Is Apple Pay available for checkout?'],
    'menu': ['What are the business hours at NovaBank?'],
    'greeting': ['Good evening, everyone.'],
    'thanks': ['Very helpful, thank you.'],
    'goodbye': ['Never mind for now.'],
    'unverified-status': ['Has my transfer completed?', 'Did the payment succeed?'],
    'not-loans': ['Is there a mortgage product?', 'Do you offer a loan to buy a bike?'],
    'not-branches': ['Can I visit a branch nearby?'],
    'receipt': ['Can I download a receipt for a payment?'],
    'view-limit': ['Where do I check my transfer cap?'],
    'bills': ['Where are utility invoices listed?'],
    'savings': ['Can Nova explain savings interest?'],
    'payments': ['Where is the transfer review screen?'],
    'qr-demo': ['Can the app read a QR image?'],
}


@pytest.mark.parametrize('topic,question', [(topic, question) for sample in (DEVELOPMENT, FRESH)
                                         for topic, questions in sample.items() for question in questions])
def test_customer_guidance_without_selector(client, alice, question, topic):
    _, _, token = grant_for(client, alice, question)
    raw = 'A plain synthetic candidate.'
    expected = UNVERIFIED_STATUS if topic == 'unverified-status' else ANSWERS[topic]
    assert preview(client, token, raw) == finish(client, token, raw) == expected


def test_payment_how_to_cannot_substitute_for_unverified_status(client, alice):
    _, _, token = grant_for(client, alice, 'Did my transfer go through?')
    assert preview(client, token, 'ANSWER:payments') == finish(client, token, 'ANSWER:payments') == UNVERIFIED_STATUS
