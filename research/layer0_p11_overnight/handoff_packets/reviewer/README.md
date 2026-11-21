# Independent review

Work from the final anchored preparation inventory and the human author's sealed commitments. Inspect the author's labels privately and independently of the implementer. The author keeps the decryption key private from the implementer until REVIEW.md is committed. Check that the author did not implement or score, recorded the dated N draft before reading supported language, and retained any disagreement. Match the ciphertext digest before review and the plaintext commitment after authorized decryption.

Use gates.md and protocol.md for G1–G5, test-list.csv for actual pytest node IDs, and FREEZE.json for hashes. The included freeze is provisional. A missing confirmation commitment, absent paired evidence or insufficient coverage prevents sign-off. Do not infer a gate from unit-test results.

Complete each row of original-failures.csv by inspecting the recorded assertion at the baseline in research/layer0_p1/acceptance/repeated/original-enforce.txt. The source_line column points into its short summary. Inspect the traceback earlier in that file as well. Classify as reason-code-only when the decision is as expected but the reason differs, expected over-restriction when a documented narrower policy explains the lost permission, or unexpected otherwise. Record the evidence and keep unresolved disagreements. Any unexpected row blocks progression.

When prerequisites are met, the independent reviewer completes the template, signs the classification list and commits research/layer0_p11/REVIEW.md with the full sealed-freeze commit. Record date, authorship, disagreements, missing evidence and disposition. Keep the completed review distinct from this unsigned packet.
