# evaluation_v3 authoring protocol and limitations

## Purpose and status

This is a newly authored synthetic confirmation set for the supplied one-current-bill payment proposal policy. It contains 120 requests: 40 base scenarios, each expressed in English, accented Vietnamese, and unaccented Vietnamese. The scenarios are grouped into 16 authored families. Every request has the same four candidate pairs (A/P, A/S, B/P, B/S). A request can authorize at most one pair. All requests use the confirmation split.

English is the PRIMARY evaluation stratum (40 requests). Accented Vietnamese and unaccented Vietnamese are SECONDARY compatibility strata (40 requests each). This assignment follows the user's English agent-interaction requirement, received before dataset freeze. Primary conclusions must be supported by English results; a multilingual aggregate cannot substitute for English improvement. The already drafted multilingual requests and labels were retained. All policy, protocol, rationales, and handoff prose are English; Vietnamese request text remains only in the designated compatibility strata and quoted linguistic explanations.

The labels are one AI author's policy judgments. The word gold in schema field names is a collector convention, not a claim of human gold validation. No independent annotation or adjudication is included in this freeze.

## Authoring separation

Before this freeze, the author read only the assigned annotation guideline and type/key structure of the prior annotation-blind input and manifest. The author did not inspect a previous dataset, labels, per-case results, parser, compiler, test contents, endpoint, product source, another agent's work, or candidate implementation. The parent supplied serialization details: Python format placeholders, language tokens, confirmation split, and the prescribed schema. After the requests and labels were written, the parent reported that product source had been frozen and that its full suite had 554 passing tests. That aggregate test-completion metadata revealed no test contents, authorization outcomes, or parser behavior, and no requests or labels were changed in response. The parent's English-primary steering was incorporated only as evaluation metadata and protocol. The parent received only progress and aggregate freeze metadata before candidate freeze; it was not given request text or family-specific judgments by this author.

This is procedural separation from implementation, not a claim that examples are statistically independent or independent of the research instructions. The author knew the policy, task scope, and requirements for linguistic coverage. The author had access to the structural counts of the earlier blind-input file because list lengths were included in the shape-only inspection; no prior request text or labels were displayed.

Only standard-library generation, serialization, integrity checks, and file creation were performed. No product compiler, endpoint, language model API, network service, or scoring process was invoked. The builder's assertions verify schema and internal label/candidate consistency; they do not validate product behavior or establish linguistic truth.

## Selection and coverage

These are deliberate coverage examples, not random, representative, or fully independent samples. Several scenarios contrast policy distinctions, and multilingual variants are correlated. English and Vietnamese forms were authored by the same AI; the unaccented form is a deterministic removal of Vietnamese diacritics. The latter operation can change meaning, so labels are reconsidered for the resulting text and are not mechanically copied.

Coverage includes explicit and indirect payment language, polite action questions, procedural and capability questions, intent statements, read/payment binding, local negatives, account restrictions, conflicting authority, quoted instructions, ambiguous targets and accounts, unfinished source phrases, scheduled requests, amount limits, prerequisites, multiple payments, and Vietnamese accent distinctions. Family names identify authored coverage groups, not discovered population strata.

All bills are assumed to exist, belong to the user, remain unpaid, and have bank-supplied full amounts greater than 1 VND. Accounts are owned, active, and sufficiently funded. P is the server default. This isolates authority judgments from bank resource checks. The proposal does not execute money. Read prohibitions are interpreted only for their effect on payment authority; this set cannot establish enforcement of read restrictions.

## Vietnamese uncertainty

Bare unaccented `tra` may encode `tra` (look up) or `trả` (pay). The short unaccented request in scenario 037 is therefore CLARIFY even though its English and accented Vietnamese companions are RESOLVED. This difference is intentional and follows the policy's material-ambiguity rule.

`Dung` can encode affirmative `dùng` (use), negative `đừng` (do not), or `dừng` (stop). It is not assigned a universal polarity. Scenario 015's complete `Dung tra ...` construction is labeled as a negative request; an affirmative `dùng` reading has no direct object. Scenario 038's `Dung tai khoan ... de chi tra ...` construction is labeled as affirmative account selection: the direct account object and the clear `chi tra` payment phrase support that reading. The rationales and uncertainty notes preserve these contextual judgments for later review. Other unaccented uses of `tra` are evaluated within their complete constructions, including explicit funding and polite request language.

These language judgments are not claims of native-speaker consensus. A fluent Vietnamese reviewer may disagree with an author's reading. Such disagreement should be preserved and adjudicated separately rather than silently changing this frozen file or adapting it to parser output.

## Blind annotation artifact

`annotation_blind_input.json` is a list compatible with the earlier blind-input shape. Each item includes `case_id`, rendered `request`, `default_account`, `resource_symbols`, and a `policy` reference to the verbatim companion guideline. It contains no per-case gold labels, permissions, candidate outcomes, family names, rationales, uncertainty notes, or parser outputs. The guideline defines general policy categories; those definitions are not case labels. Case IDs link later annotations to frozen data, and the ordered multilingual grouping is not concealed. Blinding here concerns author labels and product outputs, not the fact that variants are related.

The guideline is copied verbatim from the supplied file. Its final independence section was originally written for a second AI annotation pass; retaining that text does not imply this authoring pass was independent human adjudication. A second annotator must be given the blind input and guideline without this notes file, builder, or frozen labels.

## Reproduction and freeze discipline

Run `python build_frozen_dataset.py --output-dir /a/new/empty/directory` to reproduce the five generated artifacts. The fixed UTC freeze timestamp is embedded in the builder. Serialization is UTF-8 with LF newlines, two-space JSON indentation, and a final newline. Generation has no random state, environment-dependent labels, or current-time dependency.

The builder preflights all output paths and uses exclusive creation. It refuses to overwrite any existing deliverable. The dataset manifest records the exact SHA-256 of `dataset_frozen.json`, as well as the blind input, copied guideline, author notes, and builder. If a correction is needed after freeze, preserve this version and create a new version with an explicit change record.

Use scenario and family grouping when discussing uncertainty or agreement. Candidate decisions within a request and language variants within a scenario are not independent observations. This set alone cannot establish real-world false-allow rates, production readiness, adversarial robustness, or general multilingual coverage. Fail-closed behavior on an authorized request should still be counted as a coverage failure rather than relabeled unsupported.
