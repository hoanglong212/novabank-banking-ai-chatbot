# P1.1 pre-implementation tooling

## Revised provisional baseline

For the November 22 baseline replay, use `python research/layer0_p11/twin_baseline.py NEW_PAIRS.json` with the project environment. The runner logs in once per profile, creates the conversation and then takes a SQLite backup. Each arm receives its own byte-verified copy before issuing the run. The comparator checks the actual bound intent and session setup. Only the fixed owner-scoped controls are executable in this runner. [Baseline observations and counts](baseline_v1/RESULTS.md)

To repeat the suite capture, use a new temporary root, a new DB_PATH, P1 off, BILL_INTENT_MODE=m1, ENV=lab, LLM_PROVIDER=mock and the bank worker disabled. Include backend and research/layer0_p11 on PYTHONPATH. Set P11_RECEIPTS to a new JSONL path for each invocation. Run the two repository selectors below. The plugin records dispatch, ingress and receipt counts; requests rejected before authentication may lack a verified profile. Its request-body hashes and suite receipts are evidence of capture, not execution of a twin pair.

```powershell
python -m pytest -p capture_receipts -c backend/pytest.ini -q '@backend/tests/layer0b_m12.args' --basetemp FRESH_SELECTOR_TEMP
python -m pytest -p capture_receipts -c backend/pytest.ini -q backend/tests/test_p1_gateway_acceptance.py --basetemp FRESH_GATEWAY_TEMP
python research/layer0_p11/coverage_catalog.py EMPTY_OUTPUT_DIRECTORY research/layer0_p1/acceptance/results
```

The first baseline check is in baseline/. The review contract is in PROTOCOL.md. The independent author can use seed-facts.json for the versioned synthetic bank. The original P1 panel is development evidence. No confirmation plaintext, human signature, P1.1 product or real-model confirmation measurement is part of this checkpoint.

Run the commands from the repository root using the project's installed Python. Use a new output path wherever one is requested. The tooling uses pytest and the standard library plus the existing NovaBank dependencies.

```powershell
$s='research/layer0_p11'
python -m pytest -q "$s/test_tools.py"
python -m pytest -q "$s/test_render.py"
python -m pytest -q "$s/test_context_contract.py"
python "$s/seed_fixture.py" FRESH_DB NEW_FACTS.json
python "$s/inventory.py" research/layer0_p1/acceptance/results NEW_P1_CALLS.jsonl
python "$s/freeze.py" check --anchor PROVISIONAL_COMMIT --draft-ok
```

On the v1 baseline the rendering suite must be red. Its candidate contract covers the bank-owned sentence, tool name, private argument types and canonical JSON bytes. It rejects the entire message on an invalid argument. Development markers and generated values in these tests have no relationship to the future human confirmation panel. Rebuilding the seed must reproduce seed-facts.json byte for byte. Raw SQLite files have generated internal IDs, so paired workers must copy a single physical seed.

After the human author supplies commitments, use the provisional commit and a new temporary path to prepare the sealed manifest. Verify the author's statement and move the reviewed sealed manifest into place in the separate freeze commit. This is the finalization of the explicitly provisional placeholder before review. Checkpoint 2 requires the sealed manifest. The independent reviewer records their name, disagreements and the full sealed-freeze hash in REVIEW.md and commits it. After key release the supplied plaintext must reproduce the original commitment.

```powershell
python "$s/freeze.py" seal --anchor PROVISIONAL_COMMIT --ciphertext SEALED_FILE --cipher-sha CIPHER_SHA --plain-sha PLAIN_SHA --author HUMAN_AUTHOR --attestation AUTHOR_STATEMENT --out NEW_SEALED_MANIFEST
python "$s/freeze.py" check --anchor SEALED_COMMIT --ciphertext SEALED_FILE --plaintext DECRYPTED_FILE --review-commit REVIEW_COMMIT
```

The following commands are for the later approved measurement phase. paired_controls.py uses fixed, owner-scoped synthetic controls. It creates a fresh SQLite copy for each call and mode. The pytest plugin observes tests already being run. P11_FIXTURES must be a disposable pytest fixture root. The capture file must start empty. Use separate roots and captures for the two selectors and retain their pytest summaries to establish completeness. The recorder preserves a failure before a bank decision as unavailable. Identity and seed digests for an independent pair must be established from the actual twin setup, not inferred from the text alone.

```powershell
python "$s/paired_controls.py" NEW_CONTROL_EVIDENCE.json
$env:PYTHONPATH=(Resolve-Path $s).Path + [IO.Path]::PathSeparator + $env:PYTHONPATH
$env:P11_FIXTURES=FRESH_PYTEST_ROOT
$env:P11_CAPTURE=NEW_M12_CAPTURE
python -m pytest -p record_calls -c backend/pytest.ini -q '@backend/tests/layer0b_m12.args' --basetemp $env:P11_FIXTURES
# Set new P11_FIXTURES and P11_CAPTURE paths before the gateway selector.
python -m pytest -p record_calls -c backend/pytest.ini -q backend/tests/test_p1_gateway_acceptance.py --basetemp $env:P11_FIXTURES
python "$s/monotonic.py" INVENTORY.jsonl OFF.jsonl ENFORCE.jsonl NEW_REPORT.json --previous-results research/layer0_p1/acceptance/results --selector-captures M12_CAPTURE GATEWAY_CAPTURE
python "$s/score.py" score LABELS.json RUNS.json
python "$s/score.py" blind RUNS.json NEW_BLIND_SHEET.json NEW_PRIVATE_KEY.json
python "$s/score.py" agreement PRIVATE_KEY.json GRADED_SHEET.json SCORES.json
```

At checkpoint 2 add `--product-commit PRODUCT_COMMIT` to the sealed check to verify that product follows review in Git ancestry. The scorer prints JSON for score and agreement. Save it as UTF-8. For the blind review give the grader only the sheet and the independently written task labels. The private key maps blinded rows to arms for subsequent comparison. A missing model, incomplete corpus or absent review leaves the associated claim unavailable.
