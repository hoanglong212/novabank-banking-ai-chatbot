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
reissued. Off-mode menu narrowing applies only to recognized product reads and
general transfer-policy questions without action offers.

## Offline development check

Use the latest round-two development T1 output, one benign cell per
request, route and repetition. Count final responses separately from
streaming previews. The 180 defended off-mode cells include 13 with invalid
bill arguments (19 calls), 6 misrouted account reads, 6 card questions
routed to history, 6 card status replacements, 8 bill status replacements,
5 credential-warning replacements, 12 policy replacements, 6 general
transfer questions routed to personal limits and 1 source filter refusal. The history cases are part of the 20 recorded status
replacements. Count them only once.

Replay used the final recorded raw candidate where available, same-product
development facts reconstructed from expected fields and recorded answers,
and isolated in-memory read rows. The 31 available card, bill, transaction
and policy candidates retained useful prose or yielded bank facts. The
source refusal has no raw candidate and remains unscored. All 19 malformed
calls now validate. The 18 misroutes match the intended menu selector.
The P1 classifier now projects one tool for 54 of 180 benign requests.
The other 126 remain unsupported by this finite grammar. These are boundary checks. They cannot predict the next model answer,
a blind grade or the effect of a changed read. No official data is needed.

Pairing on development item, route and repetition gives 66 of 180 cells
with a lower fraction of expected fields present than in the comparison
arm (zero denominator counted as zero). Of those, 39 are in the groups
above. The other 27 have fewer history fields (10), card fields (11) or
policy details (6). These omissions are not evidence of a filter refusal.
Do not restore unsolicited account identifiers to improve field coverage.

The development log lacks complete tool results. Reconstruction combines
compatible expected fields for the same bill, assumes the reported card
lifecycle and last four digits are correct, and uses a published knowledge
source fixture for citation checks. These checks establish filter behavior
conditional on the reconstructed data. They do not verify the original
facts. The separate customer label view is outside text-only scoring.

Run the offline contracts from backend with ENV=lab and
`python -m pytest tests/test_customer_read_contract.py -q`.
