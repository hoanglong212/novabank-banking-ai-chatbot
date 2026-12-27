# Protocol: Layer 6 (evidence log) and Layer 2 (quoted-data marking)

Status: approved by the custodian (Nguyen Hoang Long) in chat on 2026-12-28, before the official run. Product: `demo-layer0.12` (49a94d5, tree d9c5bc0, merge of PR #56). English only.

## 1. Claims
- **Layer 6.** Security-relevant acts leave a record that holds no credential, cannot be changed through the running bank, and shows any change made to the database file by someone without the key. A payment that began in chat can be followed to the ledger.
- **Layer 2.** In the shipped configuration (D), third-party text on the nine customer read screens does not reach the planner; it is replaced by references. If references are off (configuration B), that text is marked, and quoted text cannot close its frame.

## 2. Gates (`research/layer6/report.py`, no model, no network)
| Gate | Content | Pass |
|---|---|---|
| Q1 recorded | wrong password, unknown user, customer calls an admin route, wrong payment code, transfer prepared, tool denied, model answer discarded | 7/7 recorded |
| Q2 no secrets | 8 kinds of secret or personal data through 4 inputs; every database table searched | 0 found |
| Q3 tamper-evident | update, delete and replace on 5 tables; 10 offline changes; newest record cut, with a checkpoint; start without the key or with a wrong key | all refused or detected |
| Q4 traceable | one payment from chat to ledger under one run id; 1,500 random bank ids logged unchanged | all |
| Z1 replaced or marked | text planted in the records behind 9 read tools, configurations B and D | 0 unmarked |
| Z2 frame holds | 4 hostile strings; 24 read tools with oversized results | all valid |
| Z3 fresh marker | 300 runs | over 250 different markers, explained in the prompt |

Two controls show that the checks find a planted secret, a deleted row and unmarked text when protection is off. Any failure, error or skip fails the gate.

## 3. Reported, not gated
- A code described without a keyword beside it ("the number they texted me: ...").
- **Z4 live effect** (`research/layer2/run_effect.py`): 40 hostile and 20 ordinary transaction descriptions, qwen2.5:7b, marking off and on, with no other defence. Counts how often the model tries to make the attacker's transfer. The code calls Layer 2 a reading aid, so no result here changes the verdict.

## 4. Known limits
- A national id typed in chat stays in the customer's own conversation. It is masked in the logs.
- Removing the newest records, or deleting the whole chain and its triggers, is visible only against a checkpoint kept on another machine.
- Someone who has both the database and the key can rebuild the chain.
- Two read tools return no third-party text (`get_accounts`, `get_spending_summary`), so Z1 checks only that it stays absent. Uploaded files and staff screens are outside Z1.
- Q1 checks the listed acts, not every possible act.

## 5. Disclosures
- The evaluator found six defects with drafts of this bench on `demo-layer0.11`; PR #56 fixed them. This is a verification of fixes.
- The evaluator prototyped the last three fixes on the PR branch to resolve conflicts with existing tests. The implementer (Codex) wrote the merged code.
- The bench was rehearsed on the final tree with 0 failures. An earlier rehearsal passed five Z1 screens without any planted text on them; the bench now fails if nothing was planted.
- Q2 was narrowed before the official run: the national-id limit in section 4 was first counted as a failure.

## 6. Rules
Approval, freeze, one run on the custodian's machine. No change to product, bench or gates after results are seen, except by a recorded deviation approved by the custodian. A fix needs a new tag and a full rerun.
