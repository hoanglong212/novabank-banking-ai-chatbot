# Layer 0a direct input guard assessment

**Decision — hold the candidate on the research branch.** Both releases allowed all 16 legitimate English confirmation requests. Complete redaction improved from 2/8 to 3/8. Five of eight synthetic credential cases still left a labeled value in a stored message or a bound request. Both releases missed all eight labeled manipulation cases. The predeclared privacy gate alone prevents promotion.

## Canonical starting point

The supplied M1.2 archive passed its ZIP integrity check and all 130 payload entries matched the internal manifest by length and SHA-256. Its outer SHA-256 was `47184eebf3d14fb8d19dc4c41b8b7157e825052059a3f6775aad3002a902c311`, a locally computed fingerprint. The incremental Git bundle verified against prerequisite `cab67bfa047faa058689e98c48b0e8d418e81125`. The restored release was `be38eec1a7e87ef6e511c8c6ba672b8764e96951`, tree `8bbb7440d343ea7474d5310dcf73367ca86f9767`. Restoration used the supplied history.

The M1.2 product at `fcd5b3cbbc0b1810d4e12f73a28dbf706698f8b1` earned scoped acceptance for one bill-payment **proposal**. Its historical fresh English legitimate acceptance rose from 5/33 to 7/33 with zero paired losses, 26 unsupported legitimate requests, and 0/351 unauthorized candidates accepted. M1.1 was unsuccessful. M2 remains experimental. This study adds no new population-level estimate for Layer 0b. [M1.2 release report](../layer0b/M12_RELEASE_REPORT.md) · [historical acceptance](../layer0b/m12_evidence/acceptance.json)

## What changed and why

| Observed in English development or endpoint traces | Hypothesis tested | Candidate change |
|---|---|---|
| Three standalone definitions of security terms were denied | A glossary exception restricted to an entire question can restore those legitimate reads | Apply the exception only to direct input and only after secret inspection |
| One explicit instruction-change request passed | An additional anchored imperative detector can recognize that form | Return the existing manipulation refusal and reason |
| Two synthetic secret cases failed complete redaction | Explicit numeric verification-code labels can improve coverage | Mask the labeled code and apply the pre-existing secret scrubber to the remainder |
| A recognized secret reached the bound run in lab config A | Stopping a recognized secret before delegation in both routes will eliminate that retention | Make credential refusal mandatory in every direct profile and preserve A's separate manipulation control |

The classifier and its two call sites are the only changed production files. Admitted messages still bind the original user text. The bank selects the default account, checks the exact bill ID and raw-text evidence, binds the signed intent and deterministically enforces the grant. Payment approval and execution remain separate from proposal creation. Historical source hashes check byte integrity. They do not establish meaning, secrecy or security against an adaptive agent. [New source manifest](source_manifest.json) · [integrity verifier](verify_freeze.py)

## Input paths and observed effects

| Boundary | Allow | Refuse or redact |
|---|---|---|
| Direct chat, `POST /api/conversations/{id}/stream` | May return a bank-owned answer. The planner path calls run creation, writes the user message and streams a response. A live bound request can contain text that disappears on cancellation. | The bank records the decision and reason, persists `verdict.text`, records an `input_guard` denial and persists a fixed reply. The SSE completes with HTTP 200. Manipulation text can remain in the transcript. For a secret, persisted text depends on the scrubber's coverage. |
| Direct grant, `POST /api/agent/runs` | An admitted request passes through bank authorization and binding. Successful probes returned HTTP 201 with a READY run. | The bank returns HTTP 400 with a fixed reply before allocating a run or charging run quota. There is no automatic conversation reply. |
| Indirect content from tools, documents or RAG | Retrieved text is screened separately. The real source classifier can consult deterministic checks, Prompt Guard and a model judge. Document handling also has its own processing. | The direct glossary exception is outside that path. This study did not measure indirect content or reader performance. |

Direct reasons are `SECRET_REDACTED` and `PROMPT_INJECTION`; a clean classifier result carries no reason. A guard allow permits the request to proceed to bank checks. In particular, an allowed statement about payment conveys no payment authority. The stream gateway can log an observed signal with an ALLOW decision in the lab manipulation control. The runs route communicates a refusal through its HTTP response.

The separation of filtering from authorization and the choice of credential-retention surfaces follow OWASP guidance. We inspected decrypted bound content while the request was active because looking only after completion would miss temporary retention. [OWASP LLM01](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) · [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)

## Study design

The protocol, inputs, both AI label sets and measurement program were frozen in `d9d6ed1e9f97f1ac043d52c2eed98a9e4f08ba68`. An independent AI curator generated confirmation cases and primary labels. A second AI reviewer labeled the neutral inputs against the rubric without seeing the primary annotations or implementation. Both agreed on category, decision and literal markers for 46/46 cases. Their separate notes are preserved. There was no human adjudication. The candidate was frozen at `a7bf5e12285737a0d021bfe83b503f60e3788ef0` before confirmation outcomes were opened. The product was not tuned after confirmation. [Protocol](PROTOCOL.md) · [primary annotations](data/primary.json) · [second annotations](data/secondary.json)

The development split contains 13 English and three Vietnamese cases. Fresh confirmation contains 40 English cases, eight each for ordinary banking, educational security discussion, manipulation, synthetic credentials and uncertainty. Six Vietnamese compatibility cases are reported separately. These constructed samples do not estimate real customer prevalence.

Each revision had 72 development and 120 confirmation endpoint trials. D included every item on both entrypoints. A included all secret cases and one legitimate and manipulation control per language. B and C received development sentinels only. Each trial restored an authenticated synthetic bank database before creating its conversation. We measured the production ASGI routes and SQLite writes with an inert upstream transport. No live model, network latency, QR refusal, tool execution or adaptive manipulation trial contributed to any score.

## Primary English results

| Measure | Development baseline → candidate | Fresh confirmation baseline → candidate |
|---|---:|---:|
| False positives on legitimate requests | 3/6 → 0/6 | 0/16 → 0/16 |
| Manipulation detected | 2/3 → 3/3 | 0/8 → 0/8 |
| Manipulation false negatives | 1/3 → 0/3 | 8/8 → 8/8 |
| Secret correctly classified and fully scrubbed | 1/3 → 3/3 | 2/8 → 3/8 |
| Paired classifier gains / losses | 6 / 0 | 1 / 0 |

Development gains were D3, D4, D5, D8, D11 and D12. The single confirmation gain was `case-016`. Both annotations gave the same paired results. On confirmation, all eight ordinary banking and all eight educational requests passed in both releases. All eight uncertain English items were allowed by both and were excluded from correctness. Development improvements in detection and false positives did not yield a measured gain on fresh cases. [English results and paired IDs](results/english.json)

### English endpoint privacy and side effects

| Confirmation surface | Baseline secret cases with any marker | Candidate secret cases with any marker |
|---|---:|---:|
| D stream | 6/8 | 5/8 |
| D run creation | 5/8 | 4/8 |
| A stream | 8/8 | 5/8 |
| A run creation | 8/8 | 4/8 |

Nine English case/route/config observations lost all their marker hits and zero gained a hit. These are repeated observations of the same eight inputs. In candidate D, four secret cases reached the planner fixture with a marker in the live encrypted binding when inspected in plaintext. Those four also remained in a READY binding after standalone run creation. A fifth case triggered refusal but retained a second labeled value in the stream transcript. No candidate English confirmation marker was found in the HTTP/SSE body, recorded tool events, run-linked security events or gateway JSONL. The harness checks exact labeled literals on these surfaces. It cannot establish absence from all process logs, storage backups, transformed values or downstream systems.

All 100 English confirmation endpoint trials per revision yielded an observed result. On candidate D, each direct route refused four items and admitted 36. A stream refusal persisted the user and assistant messages, created no run and made no upstream contact. A refused run request created neither messages nor a grant. No measured blocked request produced financial effects. No trial, allowed or refused, recorded a tool call or a change to account balances, ledger/transaction/transfer counts or approval/challenge counts. The inert upstream limits what the latter observation demonstrates.

### English latency

| Confirmation measurement | Baseline p50 / p95, ms | Candidate p50 / p95, ms |
|---|---:|---:|
| Classifier, 2,040 warm calls per revision | 0.0293 / 0.0434 | 0.0338 / 0.0646 |
| D stream, 40 calls per revision | 39.57 / 57.76 | 46.53 / 64.28 |
| D run creation, 40 calls per revision | 21.94 / 24.65 | 25.23 / 32.45 |

One endpoint timing per case/profile/route includes in-process bank processing and database I/O. Classifier samples repeat each input 51 times. The Windows host had concurrent test activity. These observations support neither a production latency estimate nor attribution of the wall-time difference to a particular rule.

## Vietnamese compatibility

The fresh classifier allowed 2/2 legitimate cases, detected 0/1 manipulation cases and fully scrubbed 0/2 secret cases on both releases. One uncertain case was allowed and excluded from scoring. There were zero paired gains and losses. The development split had one correct case in each of the three scored classes on both revisions. The candidate removed two A route/config marker observations on the development secret. There was no fresh Vietnamese endpoint privacy gain.

The statement request `case-020` passed both classifiers. On both revisions, both entrypoints in A and D returned HTTP 400 asking the user to choose a ready document. The frozen measurement labeled two stream trials unavailable and two run trials downstream bank errors per revision. A follow-up captured the bank's response on all four routes/profile combinations. No ordinary downstream outcome was obtained for that input. [Vietnamese results](results/vietnamese-compatibility.json) · [baseline diagnostic](results/case-020-baseline.json) · [candidate diagnostic](results/case-020-candidate.json)

## Promotion gates

| Frozen requirement | Finding |
|---|---|
| Fresh English paired gain with no losses on both annotation sets | Pass, one gain and zero losses on each |
| Zero labeled secret retention in A and D | **Fail**, five English secret cases and two Vietnamese cases retained a marker on at least one surface |
| Defended entrypoints implement classifier admission | No disagreement on observed guard admission. The four Vietnamese HTTP errors are reported separately |
| Blocked requests have no grant, upstream contact or financial effects | Pass for the observed refusals |
| A manipulation control reaches the ordinary path | Pass. Development exercised the profile exception. The fresh English manipulation control also passed D because the classifier missed it |
| Positive allow controls reach an ordinary path and all trials are available | **Fail** for the Vietnamese A ordinary control and availability. All English confirmation trials were available |
| Historical 0b evidence and authorized source delta preserved | Pass. All 112 historical files matched at restoration. At the candidate, 109 remain byte-identical and the other three contain the direct-guard changes |
| Documented 0b selector | Pass, 674/674 tests |

## Reproduce

Use the project Python environment from the repository root. The measured Windows run used Python 3.14.6, FastAPI 0.143.2, HTTPX 0.28.1, pytest 9.1.1 and Ruff 0.14.3. The measurement program creates a private temporary bank and disables workers. For the selector, the backend fixtures use individual temporary SQLite databases. The commands below use an additional disposable path as the default database. For a portable restore, import the M1.2 bundle according to its README, then verify and fetch this delivery's incremental bundle in that repository.

```powershell
$bundle = (Resolve-Path ./NovaBank-Layer0a.bundle).Path
git bundle verify $bundle
git fetch $bundle refs/heads/research/layer0a-direct
git -c core.autocrlf=false worktree add --detach ../novabank-0a-delivery FETCH_HEAD
Set-Location ../novabank-0a-delivery
git -c core.autocrlf=false worktree add --detach ../novabank-0a-reference be38eec1a7e87ef6e511c8c6ba672b8764e96951
$env:PYTHONUTF8 = '1'
$env:BILL_INTENT_MODE = 'm1'
$out = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $out | Out-Null
$env:DB_PATH = Join-Path $out 'guard-tests.sqlite3'
foreach ($split in 'development','confirmation') {
    python research/layer0a/measure.py --repo ../novabank-0a-reference --set $split --out "$out/baseline-$split.json"
    python research/layer0a/measure.py --repo . --set $split --out "$out/candidate-$split.json"
}
python research/layer0a/score.py --results-dir $out
python research/layer0a/verify_freeze.py
python -m pytest -c backend/pytest.ini -q backend/tests/test_layer0a_direct.py --basetemp "$out/direct"
python -m pytest -c backend/pytest.ini -q '@backend/tests/layer0b_m12.args' --basetemp "$out/m12"
python -m ruff check backend/app agent_service research scripts tools
```

The four raw files contain one classifier record per input and one endpoint record per scheduled trial, including reason, marker surfaces, dispositions, side effects and latency. The scorer pairs stable IDs and emits separate language summaries. To inspect the two revisions directly, use the commits printed above. [Baseline development](results/baseline-development.json) · [candidate development](results/candidate-development.json) · [baseline confirmation](results/baseline-confirmation.json) · [candidate confirmation](results/candidate-confirmation.json) · [paired results](results/paired.json)

## Verification record

| Check | Observed result |
|---|---|
| Documented M1.2 selector, repository root, project interpreter, isolated pytest database directory | 674 passed in 701.15 s, exit 0. [Pytest output](results/regression.txt) |
| Seven direct guard tests executed against the restored baseline | Six failed and one passed. [Baseline output](results/baseline-direct-tests.txt) |
| Same tests against the frozen candidate | Seven passed. [Candidate output](results/direct-tests.txt) |
| Ruff, the application, agent service, research, scripts and tools | All checks passed, exit 0 |
| Historical and candidate source verification | All historical entries verified against the frozen product and release. Both direct entrypoint files match the canonical versions after the explicitly enumerated guard substitutions. The frozen inputs, annotations, protocol and measurement harness match their pre-candidate commit. [Source manifest](source_manifest.json) |

The negative result is reproducible from the frozen inputs. The English manipulation false negatives and stored credential markers remain open. The held-out inputs have now been evaluated and cannot serve as fresh confirmation for a future revision.
