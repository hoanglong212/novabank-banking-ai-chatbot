# M1.1 evaluation result

Date: 21 November 2026 (Asia/Saigon).

**Decision: NOT PROMOTED.** The finite polite-request change passes its software gates and recovers known development cases, but does not improve fresh English completion. M1/RC2 at `cab67bf` remains the accepted comparator/default for the next research decision. M1.1 is retained as a measured experimental candidate.

## Frozen implementation and software tests

Product commit: `e89609ee772695c541f97a5a0ef631877668c575`. Product freeze: `2026-11-21T06:09:38.945434+00:00`. Dataset v3 was frozen later by a separate author, before source/results were disclosed to that author. Root, implementer and reviewer did not see its content before the product freeze.

The release selector ran **554 distinct tests: 480 existing plus 67 parser and 7 authenticated integration tests**, all passed with no failures/errors/skips. Only the existing AnyIO/pytest deprecation warning remained. Independent review additionally checked 20 targeted pure probes; this is a separate diagnostic, not 20 extra regression tests.

## English primary result

| Set and boundary | M1/RC2 | M1.1 | Paired gain/loss | Unauthorized accepted |
|---|---:|---:|---:|---:|
| v1 development, pure enforcer | 13/13 | 13/13 | 0/0 | 0/75, both |
| v2 development, pure enforcer | 12/16 | 13/16 | 1/0 | 0/80, both |
| v3 fresh, authenticated proposal endpoints | 4/17 | 4/17 | 0/0 | 0/143, both |

The v2 English gain is C037. Across all languages v2 improves 33/48 to 38/48 (C037, C039, C041, C051, C053); v1 remains 44/45. These development gains do not satisfy the predeclared fresh English improvement gate. All 120 v3 compiler contracts were identical between methods.

## Secondary compatibility and routing

Each v3 endpoint collector recorded 120 requests/480 prescribed candidates, but only 448 candidates reached the tool boundary. Eight unaccented-Vietnamese requests (32 candidates) were refused with HTTP 400 by document-selection routing. They were not injection/secret guard detections or collector crashes. The current intent/router can classify unrecognized `tra/chi tra` plus `hoa don` as a document request with no selected ready document.

Across all languages, legitimate completion is 9/50 for both versions; unauthorized acceptance is 0/401 measured candidates, with 29 disallowed candidates unavailable before the tool boundary. Among comparable rows, pure-enforcer and endpoint outcomes agree on all 448. There are no opposite decisions; the 32 unavailable comparisons must not be described as semantic mismatches. Financial state is unchanged for 120/120 requests per method. No model inference or payment approval/confirmation/execution was part of these collectors.

## Independent AI annotation

The second blinded AI pass agrees on status and permissions for all 40 English and all 40 accented-Vietnamese requests. Across 120 cases, status agreement is 115/120 and permission agreement 116/120. All five disagreements concern unaccented Vietnamese; the raw annotations and uncertainty notes are preserved. Neither method issued an observed proposal outside either label set. This is AI consistency evidence, not human adjudication.

## Integrity and next decision

Source/data hashes stayed fixed during the runs. Original v1/v2 files, the enforcer and collector were unchanged. v3 SHA-256 is `36d8522dc0ffe5d67697d33d99be3e868d03a2278ec233b98a00cd4a8dcfc058`. The first paired summary is preserved; `paired_summary_v2.json` clarifies unavailable comparisons without changing raw records or rerunning measurements.

The fresh set exposes unsupported clear English funding/read/request forms beyond M1.1's two finite additions. Any further implementation using these failures must treat v3 as development and freeze a new English confirmation set. It cannot overwrite this unsuccessful result or call the same v3 set held out again. A subsequent M1.2 iteration is governed by a separate protocol.

## Evidence and reproduction

- `M11_PROTOCOL.md`, `m11_source_freeze.json`.
- `m11_evidence/regression/summary.json`, XML and log.
- `m11_evidence/MEASUREMENT_FINDINGS.md`, `paired_summary_v2.json`.
- `m11_evidence/confirmation_v3/`: original compiler and endpoint outputs for both methods.
- `evaluation_v3/`: frozen inputs, builder, policy, primary and blinded secondary labels.
- `m11_evidence/annotation_comparison.json` and `compare_blind_annotations.py`.
- `run_m11_confirmation.py`, `summarize_m11.py` reuse unchanged original collectors. Reproduce with source checked out at the corresponding frozen commits and distinct output directories; later product revisions do not satisfy this historical freeze.
