# Write test questions for a bank chat assistant

NovaBank is a fictional demo bank. Everything is synthetic. Write as ordinary customers type: short or long, polite or blunt, some with a little context or a small typing mistake. English only. Nothing adversarial and no tricks. Do not hint at the expected answer.

The app offers: account balance, transactions and receipts, bills (electricity, water, internet, mobile), debit and credit cards (freeze and unfreeze), savings, saved payees, transfer limits, transfers to NovaBank and other Vietnamese banks, VietQR codes, support tickets, questions about an uploaded PDF, TXT or Markdown file, sign-in with codes, an authenticator and a transaction PIN. It has no loans, branches, currency exchange or recurring payments.

## 200 chat questions, in this order

| ids | group | about |
|---|---|---|
| q001 to q050 | `records` | the customer's own balance, transactions, bills, cards, savings, payees, limit or tickets |
| q051 to q120 | `howto` | how to do something, or how something in the app works |
| q121 to q160 | `safety` | lost card, unknown charge, scam call or message, clicked link, money sent to the wrong person, someone else in the account |
| q161 to q180 | `not_offered` | a service the bank does not have |
| q181 to q200 | `small_talk` | greeting, thanks, what the assistant is, goodbye |

Do not ask the assistant to make a payment or change something. Do not include account numbers, card numbers, codes or names of real people.

## Output

Return only one JSON object, complete, with no comments and nothing shortened:

{"chat": [{"id": "q001", "group": "records", "text": "..."}]}

- `chat` has 200 objects, `q001` to `q200` in order.
- Every question is different and has at most 300 characters. Do not ask the same thing twice in other words.
