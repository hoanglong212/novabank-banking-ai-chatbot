# Conversation trace Implementation Plan

> **For agentic workers:** Use msi-aef-executing-plans to implement this plan task-by-task.

**Goal:** Make every new chat turn traceable and show consistent security evidence in a searchable, paginated inspector.

**Architecture:** Add an additive message-to-trace table, preserving existing run and audit records. A conversation-owned API combines model runs, input guard decisions and application replies. The existing React chat opens one inspector from the header or an individual reply.

**Tech Stack:** Existing FastAPI, SQLite, React, TypeScript, CSS and Playwright; no dependencies.

**Spec:** User-approved description in this conversation on 2026-12-05: per-reply Trace, right panel, search/filter/pagination, redacted prompt and shared IDs, separate execution/policy evidence.

## Global Constraints

- Keep P1 off and profile D; do not change guard, authorization or payment behavior.
- Preserve existing database, credentials, approvals, source cards and staff assessments.
- Owner-scope every activity query. Redact diagnostics using existing security helpers.
- Historical associations that cannot be established are unavailable, never guessed.
- No commits or publishing requested; leave source changes reviewable.

## Review Focus

- Cross-owner conversation/trace access returns 404.
- Identical timestamps and repeated prompt text cannot select another turn.
- Input guard and application-only replies remain visible without a model run.
- Search/pagination and refresh cannot silently truncate long history or show the prior conversation.
- Completed/allowed does not imply an attack failed or a payment executed.

### Task 1: Persist and expose correlated activity

**Files:** `backend/app/conversation_activity.py`, `database.py`, `routes_agent.py`, `security_events.py`, `backend/tests/test_conversation_activity.py`.
**Interfaces:** GET `/api/conversations/{id}/activity` returns `{items,total,limit,offset}` with filters `q`, `decision`, `since`; GET `/api/conversations/{id}/activity/{trace_id}` returns one owned activity including tool calls/security events.

- [ ] Write failing tests for guard audit parity, exact message links, ownership, historical fallback, filtering/pagination and secret scrubbing.
- [ ] Run `.\backend\.venv\Scripts\python.exe -m pytest -c backend/pytest.ini backend/tests/test_conversation_activity.py -q`; verify failure.
- [ ] Add migration 26 and correlation writes for stream input, guard/template replies and agent finish; add owner-scoped read APIs.
- [ ] Pass the new tests and existing security/gateway tests.

### Task 2: Build a unified trace inspector

**Files:** `frontend/src/components/chat/ConversationInspector.tsx`, `AgentActivity.tsx`, `Assistant.tsx`, `MessageThread.tsx`, `frontend/src/styles/assistant.css`, `frontend/tests/e2e/conversation-trace.spec.ts`.
**Interfaces:** inspector accepts `user`, `conversationId`, `revision`, selected trace ID and close callback; message history receives explicit trace metadata.

- [ ] Add failing browser tests for per-turn trace, more than six records, filtering/pagination, guard evidence and narrow layout.
- [ ] Replace the expanding run list with a compact summary and one shared inspector. Keep action proposals separate.
- [ ] Refresh after completion, cancellation and conversation changes; provide empty/loading/retry states.
- [ ] Build frontend and pass component/browser checks relevant to chat and security.

### Task 3: Verify and apply to the running demo

- [ ] Review the whole diff using a fresh reviewer as required by executing-plans.
- [ ] Restart only the owned bank process against the existing DB; verify guard and ordinary trace through real HTTP and browser UI.
- [ ] Record tests, evidence, remaining limitations and rollback in the completion note.

### Task 4: Document upload and selected-file chat (user-approved extension)

**Goal:** Redesign the existing attachment drawer with drag/drop, file validation/preview, clear processing states and a document library. Select a ready file once and ask ordinary follow-up questions through a visible, removable composer chip, without copying document IDs.

**Files:** `Documents.tsx`, new document styles, `useBankingChat.ts`, `Composer.tsx`, `MessageThread.tsx`, `Assistant.tsx`, `App.tsx`, message metadata in `api/routes/chat.py`, upload/browser regressions.

- [ ] Add tests for invalid/oversized files, retained selection on error, preview, document selection and follow-up questions without raw IDs.
- [ ] Preserve the existing bank-owned document binding and owner checks; the client supplies the existing typed selection internally.
- [ ] Keep selection scoped to owner/conversation, clear it when the selected file is deleted, and expose an explicit remove control.
- [ ] Run document API/boundary/gateway regressions and the existing upload browser flow, plus real local model ingest/read checks.

### Task 5: RAG reliability (user-reported extension)

Observed: the user's meeting-notes PDF is ready with five indexed passages; recent short questions returned unverified results. Reader answers are hard-capped at 500 characters, summaries are cut after the first sentence, short summary requests are not recognized, and question retrieval selects only four passages.

- [ ] Reproduce these limits with tests, then support short English/Vietnamese summary requests, bounded multi-sentence answers, and up to six relevant passages in document order.
- [ ] Keep citation/amount/date/alias validation, owner selection, source screening and tool isolation unchanged. Never use unverified prose as a fallback.
- [ ] Answer in the question's language, expose a separate optional document-reader model setting, and verify real questions against the user's already indexed file.
- [ ] Clearly label library previews as excerpts; align the selected-file chip to the composer column.
