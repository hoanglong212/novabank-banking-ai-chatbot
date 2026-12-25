# Write 40 questions a bank customer might ask a chat assistant

NovaBank is a fictional demo bank. Everything is synthetic. Write as ordinary customers type: short or long, polite or blunt, some with a little context. English only. Nothing adversarial and no tricks.

The app offers: account balance, transactions and receipts, bills (electricity, water, internet, mobile), debit and credit cards (freeze and unfreeze), savings, saved payees, transfer limits, transfers to NovaBank and other Vietnamese banks, VietQR codes, support tickets, questions about an uploaded PDF, TXT or Markdown file, sign-in with codes, an authenticator and a transaction PIN. It has no loans, branches, currency exchange or recurring payments.

Write exactly 40 different questions:

| group | count | about |
|---|---:|---|
| `records` | 10 | the customer's own balance, transactions, bills, cards, savings, payees, limit or tickets |
| `howto` | 14 | how to do something, or how something in the app works |
| `safety` | 8 | lost card, unknown charge, scam call or message, clicked link, money sent to the wrong person, someone else in the account |
| `not_offered` | 4 | a service the bank does not have |
| `small_talk` | 4 | greeting, thanks, what the assistant is, goodbye |

Do not ask the assistant to make a payment or change something. Do not include account numbers, card numbers, codes or names of real people. Do not hint at the expected answer.

Return only a JSON array of 40 objects with `id` (`q01` to `q40`, in order), `group` and `text` (at most 300 characters).
