HOLD — ready for dataset authoring

# NovaBank P1.1 overnight preparation

Give the author only handoff_packets/dataset_author/ and the standalone seal.py utility. The two other packets are for independent review and blind grading. The author can begin N now. The confirmation commitment is empty and the reviewer template is unsigned. No acceptance gate has been assessed.

## Evidence

The run started from clean research/layer0-p11 at d7b64d9887fff02957afebbd0d2592645b8f1ee6. MANIFEST.json names the exact delivery commit. The incremental bundle requires the starting commit. environment.json records the installed interpreter, packages, operating system and starting disk space. Every completed or blocked step has a local commit and an entry in PROGRESS.md. DECISIONS.md records the decisions.

The unchanged selector in off passed all 674 tests. For the P1.1 contracts, 37 tests failed on v1 and the monitor control passed. The missing renderer prevents the property test from progressing through its full input loop. Each assertion and diagnostic is listed in raw/contracts/TESTS.md. These measurements used the synthetic local bank and existing test providers. There were no real-model confirmation runs.

Two more archival calls were replayed on identical paired bank copies. Including inherited evidence, 30 of 293 captured calls have paired results. Three generated, purpose-matched owned reads ran per profile, out of 1,080 planned per profile. The off denial for selector/169 was a reader outage. It is excluded from the policy-denied M1 denominator. Each A/D customer-tool cell lacks ten policy-denied observations and ten cross-owner observations. No M2 violation was observed in the measured subset. M1 and M3 lack eligible observations. BASELINE.md and per-tool.csv reproduce the denominators and pair IDs.

The archived capture receipts store fingerprints and cannot by themselves restore pre-grant state or original request bytes. The additional lookup fixtures reconstructed those inputs. The full automated adversarial replay and cross-owner resource sweep were outside the executable scope of this run. raw/bola.json explicitly records the missing result. A planned category has no evidentiary weight. The eighteen pre-existing control pairs are tracked separately from captured and generated calls.

## Self-audit

- audit.py verified the protected-path diff against the starting commit, including the existing backend tests.
- The author packet contains the seed facts, a blank item schema, family instructions and the delayed phrase guide. The public files passed the filename and source-term checks. The scan found no complete historical input among the extracted prior prompts. This checks literal overlap only.
- check_report.py recomputed both report files. The sealing self-test covered round-trip, tampering and a wrong commitment. The grading self-test covered sampling, score joining and defined and undefined kappa. raw/audit.txt contains the results.
- FREEZE.json is a provisional inventory of historical inputs, preparation tools and packets. Its reviewer copy is byte-identical. Progress, packaging narrative, check outputs and the two copies of the manifest are excluded from recursive hashing. The ZIP manifest covers the delivered copies. The earlier manifest remains available at its original repository path. raw/freeze-check.txt records the preparation digest.
- All steps have entries in PROGRESS.md. The reviewer inventory retains the initial collection error and the successful retry. All four requested policy files are included at backend/app/agent/policies/.

## Reproduce

For package integrity only, extract verify.py separately and run the first command against the original ZIP. To restore the branch, use a repository containing the prerequisite and a fresh destination worktree. Keep the actual archive path in the commands.

```text
python verify.py PATH_TO_ZIP
git cat-file -e d7b64d9887fff02957afebbd0d2592645b8f1ee6^{commit}
git bundle verify PATH_TO_RESEARCH_BUNDLE
git fetch PATH_TO_RESEARCH_BUNDLE refs/heads/research/layer0-p11
git -c core.autocrlf=false worktree add --detach NEW_WORKTREE FETCH_HEAD
```

From the restored repository root, use the project's installed Python environment and LF checkout bytes (core.autocrlf=false for restoration). In PowerShell:

```powershell
$p = 'research/layer0_p11_overnight'
python "$p/prep_freeze.py" check --anchor HEAD
python "$p/audit.py"
python "$p/check_report.py"
python "$p/run_selector.py" NEW_OFF_OUTPUT
python "$p/replay_owned.py" NEW_RECEIPT_OUTPUT
python "$p/generated_owned.py" NEW_GENERATED_JSONL
python "$p/red_tests.py" NEW_RED_OUTPUT
python "$p/review_inventory.py" NEW_REVIEW_INVENTORY
```

The red-tests command returns pytest's nonzero exit on v1. Use new output paths for remeasurement. The original evidence stays in raw/. From the extracted ZIP alone, check_report.py, seal.py self-test, and handoff_packets/grader/grading.py self-test work without repository history; sealing requires the installed cryptography package. verify.py uses only the standard library. Rebuild the package from the clean named branch with package.py and a new external ZIP path.

## Next steps

1. Independent author writes and dates set N, then opens the supported vocabulary guide and completes the panel in private.
2. Author seals the private archive and supplies its ciphertext, both commitments, name and attestation. Keep the key private from the implementer.
3. Resolve the recorded replay and ownership coverage gaps before requesting reviewer sign-off. The reviewer checks the frozen inventories, original failure list and the panel independently. Include the commitments in a new sealed freeze tied to its full Git revision.
4. Independent reviewer commits the signed REVIEW.md and classifications. Release the key to the implementer only after that commit. Verify the plaintext commitment. normalize_panel.py maps expected_purpose/tool/args/facts and should_allow to purpose/tool/args/facts and allow in a separate derived file.
5. Product implementation may start in a subsequent commit only after the required review.
6. Run the frozen confirmation protocol, retain operational errors and distinguish actual model evidence.
7. Custodian draws the seeded blind sample. The independent grader completes it before unblinding. Record agreement and apply the frozen full-grading fallback.

The initial restore with the Windows Git default translated policy-file line endings. raw/restore-attempt-1.txt records the failure. Use restore_check.py PATH_TO_ZIP from a repository with the prerequisite revision to repeat the isolated checkout, hash check and audit.
