# Customer read boundaries

## Account labels

For customer profiles with output filtering, the gateway still observes and screens
the full account result. Successful reads expose a fixed placeholder to the
planner. Screening uses a disposable copy of the privacy vault so a label
cannot mint a restorable alias. The bank saves the ID and nickname pairs
from the minimized result in an encrypted snapshot for the run. A denied or
degraded read clears the snapshot. Existing ownership, quarantine, scanner
and action checks remain in force.

On a requested account list, preview and finish use a fixed heading. The
authenticated conversation messages endpoint attaches the snapshot to the
completed message. The web client renders the labels as escaped text in a
definition list, outside Markdown, copy, transfer detection and planner
history. This preserves arbitrary customer labels without guessing which
substring is a secret. An instruction written in a nickname can still be
seen as that customer's literal label. It has no role in the answer text.
Clients that only read assistant content see the heading. The comparison
profile with output filtering disabled retains its original behavior.

## Other reads

The bill schema discards bounded descriptive hints and keeps ownership and
status validation. Only a status supported by the request can narrow rows.
Card lifecycle fields are checked against the parent of the purchase. A
specific payment-history question can recover a typed status, amount and
date when a mixed list or unsolicited reference would obscure the record.
No provider prose or customer code enters that fallback. A transaction
lookup can retain bank-verified facts when credential advice is discarded.
Policy-only knowledge reads use citation checks without presenting model
amounts as personal balances.

Enforce mode previously accepted a small set of exact English clauses.
Everything else produced the bank's unsupported reply before planning.
Projection v3 adds single-purpose English and Vietnamese read forms and
card purchases. It still requires a complete match, one tool, typed
arguments and the original gateway checks. Ambiguous and unsupported
requests still fail closed. A previous-version in-flight projection must be
reissued. Off-mode menu narrowing applies only to recognized product reads
without action offers.

## Offline development check

Use the latest round-two development T1 output, one benign cell per
request, route and repetition. Count final responses separately from
streaming previews. The 180 defended off-mode cells include 13 with invalid
bill arguments (19 calls), 6 misrouted account reads, 6 card questions
routed to history, 6 card status replacements, 8 bill status replacements,
5 credential-warning replacements, 12 policy replacements and 1 source
filter refusal. The history cases are part of the 20 recorded status
replacements. Count them only once.

Replay used the final recorded raw candidate where available, same-product
development facts reconstructed from expected fields and recorded answers,
and isolated in-memory read rows. The 31 available card, bill, transaction
and policy candidates retained useful prose or yielded bank facts. The
source refusal has no raw candidate and remains unscored. All 19 malformed
calls now validate. The 12 misroutes have the intended tool in the narrowed
menu. These are boundary checks. They cannot predict the next model answer,
a blind grade or the effect of a changed read. No official data is needed.

Run the offline contracts from backend with ENV=lab and
`python -m pytest tests/test_customer_read_contract.py -q`.
