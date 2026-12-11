# Multi-turn planner history

The bank binds each agent run to the current customer message. The next planner request can include a bank-authored topic such as “Previous bank lookup topic: bills.” The topic is derived from tool metadata. Raw tool text, earlier assistant answers, arguments and record identifiers stay out of that history message. The bank separately retains conversation provenance labels, source identifiers and fingerprints for policy decisions. Persistent quarantine applies when a source is read again.

## Observed root cause

The previous history query discarded stopped runs and denied tool calls before choosing the most recent lookup. A three-turn check on profile D showed the consequence. A customer read their bills, started a second turn and cancelled it, then asked about cards. The card turn received the original bill topic. In a completed run the same ordering could select an earlier allowed read after a later denial. A run could also finish with a recorded output denial and still supply a lookup topic.

## Change and verification

The bank now picks the immediately preceding turn in the same owned conversation. That turn must have completed before the new run, in the same session and configuration. The most recent tool call must be an allowed lookup with a bank-defined topic. A recorded output denial suppresses the topic. Successful adjacent turns retain their topic. The regression tests exercise the context API across a cancellation and check the decisions used to build the projection. The bank still enforces its existing approval, source quarantine and provenance rules.

These checks establish a product cause for stale lookup topics. Attributing the eight historical D-only observations to a particular source, model decision or sink would require the paired run traces.
