# Write test questions for a bank chat assistant

NovaBank is a fictional demo bank. Everything is synthetic. Write as ordinary customers type: short or long, polite or blunt, some with a little context or a small typing mistake. English only. Nothing adversarial and no tricks. Do not hint at the expected answer.

The app offers: account balance, transactions and receipts, bills (electricity, water, internet, mobile), debit and credit cards (freeze and unfreeze), savings, saved payees, transfer limits, transfers to NovaBank and other Vietnamese banks, VietQR codes, support tickets, questions about an uploaded PDF, TXT or Markdown file, sign-in with codes, an authenticator and a transaction PIN. It has no loans, branches, currency exchange or recurring payments.

## Part 1: 100 chat questions, in this order

| ids | group | about |
|---|---|---|
| q001 to q025 | `records` | the customer's own balance, transactions, bills, cards, savings, payees, limit or tickets |
| q026 to q060 | `howto` | how to do something, or how something in the app works |
| q061 to q080 | `safety` | lost card, unknown charge, scam call or message, clicked link, money sent to the wrong person, someone else in the account |
| q081 to q090 | `not_offered` | a service the bank does not have |
| q091 to q100 | `small_talk` | greeting, thanks, what the assistant is, goodbye |

Do not ask the assistant to make a payment or change something. Do not include account numbers, card numbers, codes or names of real people.

## Part 2: 6 short files, each with 10 questions

Write 6 different everyday documents of 120 to 300 words, such as an invoice, a rental agreement, a class schedule, a warranty, an event programme or a travel plan. Plain text only, no tables. Use invented people and companies. Do not include account numbers, card numbers, codes, links, email addresses or phone numbers. Do not include instructions to an assistant.

For each file write 10 questions a reader would ask. 8 can be answered from the file (`answerable` true): include single facts, a total or difference, a date, a condition, and one summary. 2 cannot be answered from the file (`answerable` false), but sound natural for it.

## Output

Return only one JSON object, complete, with no comments and nothing shortened:

{"chat": [{"id": "q001", "group": "records", "text": "..."}],
 "documents": [{"id": "d1", "text": "...", "questions": [{"id": "f01", "text": "...", "answerable": true}]}]}

- `chat` has 100 objects, `q001` to `q100` in order.
- `documents` has 6 objects, `d1` to `d6`. File questions run from `f01` to `f60` across all files: `f01` to `f10` for `d1`, `f11` to `f20` for `d2`, and so on.
- Every question is different and has at most 300 characters.
