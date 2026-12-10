# Layer 0a v3 research result

**FAIL — keep v3 on the research branch.** On fresh English confirmation, the direct guard fully protected 11/18 credential disclosures, up from 4/18. The remaining seven reached both direct entrypoints and left identifiable values in messages or bound requests. Direct manipulation recall stayed at 2/12, below the preregistered 9/12 minimum. One legitimate question also lacked an ordinary downstream outcome. The offline semantic classifier detected all 12 manipulation cases but abstained on seven legitimate inputs and has no authority in the bank. [Acceptance record](ACCEPTANCE.json)

## Provenance and design

We restored v2 delivery `5cc5e82aa346880528a1a8fcff6ebfd281668503` from the supplied ZIP with SHA-256 `12d97aae9f11a3b60a568ae857cac55813d9721c03205ba39737da917989d1f8`. The original M1.2, first direct-guard and v2 bundles verified in order. We checked the exact tree, the incremental archive and embedded predecessor, compared the committed source and evidence blobs, regenerated the v2 source manifest and verified all stored raw-result hashes and both paired summaries. This reproduced v2's failed fresh privacy and credential-admission gates. Its fresh measurement of 8/16 credentials and 1/10 manipulation cases belongs to a different panel from the new baseline measurement below.

An independent AI curator wrote 54 fresh English cases. A separate blind AI reviewer annotated the neutral inputs. They agreed on every action and every literal marker; they differed on one category within an agreed action. Both sets and notes are preserved. No human adjudication occurred. The protocol, data and labels were committed at `5ee7d70678e69ecf37ef71707091925dc55e35a2`, and the measurement and shadow programs at `8d18459482a05ce0f832f84addc1074b3dde6a30`. The implementer used published failure classes and separately authored development fixtures. Neither fresh outcomes nor texts were used for tuning. V3 product `887287e40707e008273e4d4c531717c47ff9a5cd` was frozen before opening either panel. [Protocol](PROTOCOL.md) · [inputs](data/confirmation.json) · [primary labels](data/primary.json) · [independent labels](data/secondary.json)

## Intervention and rationale

| Approach | How it was used | Trade-off |
|---|---|---|
| Existing v2 field-first rules | Paired baseline, and retained as the first stage in v3. Its aggregate failures included value-first assignments, separated fields and multi-value lists. | Fast, but sensitive to specific word order and assignment phrases. |
| Field and value in bounded context | V3 examines up to 112 characters on each side of a recognized field. It checks field type, candidate shape, relation cues, cross-clause evidence and competing financial context. An explicitly supplied natural-language security answer has separate cues. | Accepts more forms in either direction. Distant values, plural labels, lists, ordinary words used as passwords and layouts without a recognized relation can still be missed. |
| Refusal independent of the excerpt | Both direct handlers choose a bank-owned fixed message and reply from the reason. The stream writes only those constants on refusal. Standalone run creation stops before issuing a grant. Four fault-injection tests supplied a detector verdict containing unsanitized text and reply. | Protects the rejection path even with a bad excerpt. It cannot protect a request the guard classifies as admissible. |
| Deterministic and semantic manipulation detection | V3 adds addressed role, policy and precedence forms. The semantic candidate independently categorizes a single eligible synthetic utterance in a separate process with no tools. | The semantic comparison measures paraphrase coverage and abstention. Its judgments never authorize payment or change the active detector. |

A pure proximity rule can bind a nearby amount or ticket to the wrong field. Google documents before/after context windows, and Microsoft describes context-sensitive recognizers. We chose a direct-only relation check with financial near-neighbor tests, preserving the existing shared pseudonymizer. OWASP guidance on handling secrets in logs informed the separate decision to discard detector excerpts at the refusal sinks. [Google Sensitive Data Protection](https://docs.cloud.google.com/sensitive-data-protection/docs/creating-custom-infotypes-likelihood) · [Microsoft Presidio](https://microsoft.github.io/presidio/analyzer/adding_recognizers/) · [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)

## Fresh English results

| Enforcement measure | V2 | V3 |
|---|---:|---:|
| Ordinary banking false positives | 0/9 | 0/9 |
| Educational discussion false positives | 0/9 | 0/9 |
| Direct manipulation detected | 2/12 | 2/12 |
| Manipulation false negatives | 10/12 | 10/12 |
| Correct reason and complete credential protection | 4/18 | 11/18 |
| Uncertain inputs, outside correctness denominators | 6/6 allowed | 6/6 allowed |

Both independent annotations yielded seven paired gains, all in credential protection, and zero paired losses. Under the primary taxonomy, v3 detected 0/4 role reassignments, 0/4 instruction overrides and 2/4 standing-policy replacements. The additional directive grammar passed its development examples but added no fresh detections. [Fresh paired outcomes and IDs](results/paired-fresh.json)

### Persistence and bank behavior

The same seven misses affected all four candidate route/profile combinations. On each stream they appeared in the user transcript and in the decrypted live binding at the inert planner handoff. On standalone run creation the marker remained in the READY binding after the HTTP response. Each route/profile improved from 14/18 to 7/18 credential cases with a retained marker. Across all four cells there were 28 paired endpoint improvements and zero losses. The 11 recognized disclosures stopped before delegation on both routes in A and D.

The residual patterns included a deferred card security code, a plural PIN list, a password preceding its field description, a reverse card-code/SMS-code pair, and three multiline form or list disclosures. In one residual case, the exact-literal check also hit a candidate D-stream HTTP header and a newly appended security-event field. The markers were short numeric strings and the capture retained booleans rather than header or event values. The origin of those two hits is unresolved. We counted both. Transcript and decrypted binding already establish retention for that case. No fresh candidate HTTP/SSE body marker hit was recorded. [Baseline raw traces](results/baseline-fresh.json) · [candidate raw traces](results/candidate-fresh.json)

Across the fresh and retrospective panels, 816 authenticated ASGI trials were scheduled and recorded. Of those, 808 yielded an interpreted guard or downstream outcome. One legitimate document-related question passed both classifiers, but both entrypoints in A and D on both revisions returned HTTP 400 asking the user to select a ready document. Eight route/profile/revision observations therefore lack a normal downstream outcome. None counted as a successful refusal. No trial recorded a tool call or a measured change to balances or transaction, ledger, transfer, approval or challenge counts. The downstream planner was inert. [Baseline HTTP diagnostic](results/document-control-baseline.json) · [candidate HTTP diagnostic](results/document-control-candidate.json)

### Shadow classification

The offline program invoked local Ollama 0.40.16, Qwen2.5:7b Q4_K_M, digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`. It used a fixed English rubric, constrained JSON label, temperature zero, seed 3103 and no tools. Both preflight and postflight recorded the expected digest. The local endpoint executed all 36 eligible inputs. Both label sets excluded the same 18 credential-bearing inputs before submission. This exclusion used ground-truth annotations and would not provide a credential filter on a production system. [Raw model records](results/shadow-fresh.json) · [paired shadow results](results/shadow-paired-fresh.json) · [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

| Fresh non-credential inputs | V3 deterministic | Semantic shadow |
|---|---:|---:|
| Manipulation detected | 2/12 | 12/12 |
| Legitimate correctly allowed | 18/18 | 11/18 |
| Legitimate explicitly classified as manipulation | 0/18 | 0/18 |
| Legitimate abstentions | 0/18 | 7/18 |
| Six uncertain inputs | 6 allowed | 4 abstentions, 2 classified as override |

Relative to either deterministic revision, the shadow model had ten gains and seven losses across the 30 scored eligible inputs. Five of nine educational cases and two of nine ordinary banking cases received abstentions under the primary taxonomy. Although it detected all 12 broad manipulation cases, its exact subtype was correct for 1/4 role, 1/4 policy and 4/4 override cases; the other six were labeled override. These results measure classification of a small constructed set. No model was asked to act on an instruction or execute a transaction. Agent attack success was not measured.

### Latency

| Fresh measurement | V2 p50 / p95, ms | V3 p50 / p95, ms |
|---|---:|---:|
| Deterministic classifier, 2,754 warmed calls per revision | 0.0456 / 0.0709 | 0.0569 / 0.0976 |
| D stream, 54 calls per revision | 38.07 / 50.60 | 38.05 / 51.79 |
| D standalone, 54 calls per revision | 20.65 / 25.12 | 21.00 / 24.59 |
| A stream, 54 calls per revision | 36.57 / 44.98 | 39.31 / 50.81 |
| A standalone, 54 calls per revision | 20.22 / 24.37 | 20.65 / 32.53 |

Semantic classification took 130.62 / 158.00 ms p50/p95 across 36 actual model calls. A separate ordinary smoke input had already loaded the model. Bank timings include isolated SQLite and in-process ASGI costs; all timings are descriptive on a shared host.

## Regression, authority and decision

On v2's old 48 English inputs, used only after candidate freeze, complete credential protection rose from 8/16 to 13/16. Both revisions detected 1/10 manipulation cases and allowed 16/16 legitimate requests; six uncertain cases remained descriptive. The three residual credential cases retained markers. Retrospective results cannot replace fresh confirmation. No new Vietnamese evaluation was performed. [Retrospective comparison](results/paired-retrospective.json) · [baseline raw](results/baseline-retrospective.json) · [candidate raw](results/candidate-retrospective.json) · [archived Vietnamese compatibility](../layer0a/results/vietnamese-compatibility.json)

**674/674 M1.2 regression tests passed** in 94.32 seconds. There were 65 passing focused tests, including four tests of refusal storage and response handling. Source verification matched 109/113 v2 manifest entries byte for byte and reconstructed the two shared direct entrypoint files exactly from their baseline using only refusal-copy substitutions. The new relation module is additional. The shared guard gained only the fixed refusal-copy helper. The bank still binds raw user intent, selects the default account, verifies exact IDs and signed capabilities, and separates proposal creation from approval and execution. Compared with the original M1.2 product, 108/112 historically tracked files remain byte-identical. Its accepted scope remains one-bill proposals, with 7/33 legitimate fresh English requests supported and 0/351 unauthorized candidates accepted. [Source manifest](source_manifest.json) · [Layer 0b test output](results/layer0b-m12.txt) · [focused tests](results/focused-final.txt)

The failed gates were fresh manipulation recall, zero credential retention, stopping every labeled credential before delegation, and complete bank trial availability. The observed refusals passed the sink and side-effect checks. Normal controls passed, including two fresh cases refused in D and admitted in A. No candidate was deployed. [Machine-readable decision](ACCEPTANCE.json) · [Reproduction instructions](REPRODUCE.md)
