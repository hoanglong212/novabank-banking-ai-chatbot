# Conversation evidence, document upload and RAG verification

User-approved changes on 2026-12-05, prepared on `hardening-r2` without committing or publishing.

## Behavior and evidence

| Acceptance criterion | Implementation / evidence |
| --- | --- |
| Trace a specific reply | New message-to-trace records, reply Trace button, shared inspector. New guard/template/model turns have exact links. |
| Inspect long conversations | Search, decision/time filters, SQL pagination, stable message-order ties, full IDs and separate run/policy states. |
| Security log consistency | Input screening now writes a security event as well as central audit. Tool events carry explicit trace IDs; client request IDs never deduplicate or authorize a turn. |
| Preserve old logs | Earlier runs, central guard audit and individual unlinked tool events remain readable. Historical message links are unavailable rather than inferred. |
| File upload UX | Drop/browse, filename/size validation, explicit checking/ready/unavailable states, preview, retry, deletion and mobile layout. Preview requests cannot overwrite a newer choice. |
| Ask without copying IDs | Select Use in chat once. A removable chip is scoped to owner/conversation, questions stay readable and titles use filename/question. Internally the existing bank-owned document binding remains unchanged. Selected questions are limited to the backend's 1,000 characters. |
| Fix short RAG answers | Reader limit increased from 500 to 2,000 characters; no sentence/bullet truncation; short English/Vietnamese summary requests supported; six relevant passages in document order; question-language instruction. Citation/amount/date/alias validation and tool-less isolation retained. |
| Local runtime | Existing Bank/Agent/Ollama services retained, profile D and P1 off. Local launchers select already-installed `qwen2.5:7b` for the isolated document reader. No model downloads or dependency installation. |
| First-transfer email code | External `C:\COS 40005\NovaBank-terminal.md` updated with `Get-NovaTransferCode`, optional exact transfer ID and read-only active-challenge checks. All 11 PowerShell blocks parsed; helper query executed against the current schema without displaying a real code. |

## Verification

Commands use the repository's existing venv, npm scripts and Playwright suite (prefixed with `rtk proxy` in this environment).

- `backend/.venv/Scripts/python.exe -m pytest -c backend/pytest.ini backend/tests/test_conversation_activity.py backend/tests/test_security_events.py -q -p no:cacheprovider`: focused activity/security tests passed; later expanded run included historical answer coverage (17 focused cases passed).
- Gateway audit, AI cancellation and P1 acceptance subset: **105 passed**.
- OpenAPI contract suite: **127 passed** after adding fixtures/route-matrix entries for the new activity endpoints. Initial run failed in fixture setup because the new trace selector was absent; fixed and rerun.
- Document API/boundary/gateway baseline: **49 passed**; expanded document API suite with owner-scoped message labels: **16 passed**.
- Document review suite after summary fixes: **55 passed**. New language/prompt request contract and selected summary/retrieval cases: **13 passed**.
- Final combined document review/gateway suite: **66 passed** on the completed reader changes.
- The old schema boundary assertion at 501 characters was updated to 2,001 to match the explicitly increased 2,000-character contract; unknown fields, foreign citations, unsupported amounts/dates remain rejected.
- `npm run build`: passed (existing bundle-size advisory remains).
- `npm run test:components`: passed.
- Playwright trace inspector: passed; expanded upload/context/retry/preview-race checks: **4 passed**. Final combined trace/document browser run: **5 passed**, including composer alignment and owner/conversation context behavior.
- `git diff --check`: passed.

Real HTTP checks against the running demo completed MFA login, input-guard event parity, exact reply links, pagination, reason search and a real Ollama balance read without changing financial rows/balances.

The user's existing `2026-11-19-Ha-Meeting-Notes.pdf` is ready with five indexed passages (approximately 3,600 characters including overlap). Real RAG checks using Qwen produced:

| Question | Observed result |
| --- | --- |
| `summarize` | Answered with five citations, 913 displayed characters. |
| `what is mentor guide` | Explained specific guidance, three citations, 544 displayed characters. |
| `Tóm tắt tài liệu này` | Answered in Vietnamese, five citations, 886 displayed characters. |
| SWIFT code absent from the document | Returned no verified answer and no citations. |

Native evidence is untracked under the current `.local/hardening-r2-*` runtime, including `conversation-trace-verification.json`, `live-rag-verification.json` (Llama baseline), `live-rag-qwen-verification.json` (intermediate Qwen check), and `live-rag-qwen-final.json`. The baseline heading-only answer and intermediate language defect were preserved, not counted as quality successes. A consistent database backup was created before migration.

## Review

Independent read-only reviewers `/root/trace_review` and `/root/document_review` found and verified fixes for request-ID collisions, ambiguous legacy correlation, metadata-ID redaction, stale refresh/preview, chronological ordering, question bounds and summary truncation. Both reported no remaining material findings in their reviewed changes. Later prompt-language behavior was checked with protocol tests and real-file HTTP responses. Selecting a document now replaces banking welcome suggestions/quick chips with file-context guidance, avoiding accidental banking questions sent to the selected file.

## Limits and rollback

- Full repository backend/E2E suites were not run; verification targeted the changed features, security boundaries and API contracts. This is not a claim that every historical workflow passes.
- These real-model checks cover this file and these questions, not a general RAG accuracy or prompt-injection success-rate benchmark. Local model wording can vary.
- Text-based PDFs/TXT/Markdown are supported; scanned PDF OCR is not added. Library preview is an excerpt, separate from retrieved content.
- Selected-file context is in the current signed-in browser session and scoped to each conversation; after a full reload the user may select the file again. No manual document ID is required.
- Additional source tables/columns (migrations 26/27) preserve old data. Roll back the source/build to the prior branch version and restart the owned Bank process; earlier code ignores the new metadata. Do not drop audit tables or restore a backup over newer user transactions. Local reader override can be removed to restore the prior configured model.
- User-owned untracked PIN/release files were preserved. No commits, PRs, account changes or automatic payment confirmations were performed.
