# Verifying audit evidence

Set `AUDIT_HMAC_KEY` to a dedicated persistent random secret in the bank environment before starting the hosted service. Keep it outside the database and its backups. Preserve it across restarts. A local database can open before sealing is enabled. A sealed database refuses to start if the key is missing or its audit evidence fails verification. Restore the original key from separate protected storage if it has been lost.

In the running bank container, execute `python -m app.evidence_chain /data/novabank_demo.sqlite3`. Keep the JSON checkpoint outside the bank machine to detect removal of the newest records. Export it periodically and verify a subsequent snapshot with `python -m app.evidence_chain DATABASE --checkpoint PINNED_JSON`. The verifier checks each source row against its ordered HMAC-SHA256 link in a read transaction and reports the first failure it encounters. A checkpoint detects a rollback behind the saved position. Records newer than the last independently stored checkpoint can still be removed from the end of a stream without detection.

`security_events`, `banking_audit`, `audit_metadata`, `login_attempts`, and `identity_audit` each have an independent seal. The upgrade verifies the original two streams and leaves their links intact. It creates baselines from the current rows in the three added streams. Earlier history in those tables cannot be reconstructed from the baselines. A two-stream checkpoint still verifies the original streams. Export a new checkpoint to cover the added streams as well.

If the entire `evidence_links` table and all sealing triggers are deleted, the next startup with `AUDIT_HMAC_KEY` creates a new baseline from the remaining rows. The new chain can verify on its own. Detecting changes to previously checkpointed evidence after such a reset requires a checkpoint kept off the bank machine.

Savings events, ledger entries, ledger accounts, reconciliation runs and idempotency evidence retain their database immutability protections. Agent calls, runs, approvals, risk cases, sessions, outbox entries and challenges have active lifecycles. Conversation tool events, private references and messages follow conversation retention. The security-events stream records consequential decisions.

Unknown login identifiers are recorded as purpose-separated keyed digests. Successful and failed logins to known accounts retain the canonical account identity. Historical rows retain their original bytes.
