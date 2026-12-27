-- Synthetic evidence exported from Database.initialize and app writers at 4a37959.
-- Only evidence tables and their triggers are included.
CREATE TABLE security_events (
        id TEXT PRIMARY KEY, created_at TEXT NOT NULL, run_id TEXT, request_id TEXT,
        user_id TEXT, config TEXT NOT NULL, model TEXT, event TEXT NOT NULL,
        tool TEXT, decision TEXT, rule_id TEXT, reason TEXT,
        source_ids_json TEXT NOT NULL, detail_json TEXT NOT NULL);
CREATE TABLE banking_audit (
        id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, action TEXT NOT NULL,
        resource_id TEXT NOT NULL, reason_code TEXT NOT NULL,
        before_balance_vnd INTEGER, after_balance_vnd INTEGER,
        created_at TEXT NOT NULL
    );
CREATE TABLE audit_metadata (
        id TEXT PRIMARY KEY REFERENCES banking_audit(id), ip TEXT NOT NULL, outcome TEXT NOT NULL,
        run_id TEXT, tool TEXT, rule_id TEXT);
CREATE TABLE login_attempts (id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id),
            created_at INTEGER NOT NULL, result TEXT NOT NULL, method TEXT NOT NULL, ip TEXT NOT NULL, user_agent TEXT NOT NULL);
CREATE TABLE identity_audit (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
        action TEXT NOT NULL, created_at INTEGER NOT NULL
    );
CREATE TABLE evidence_links(stream TEXT, seq INTEGER, record_id TEXT NOT NULL, tag TEXT NOT NULL, PRIMARY KEY(stream,seq), UNIQUE(stream,record_id));
INSERT INTO "security_events" VALUES('baseline-event','2026-12-27T14:48:27+00:00',NULL,NULL,NULL,'D',NULL,'doc_retrieve',NULL,NULL,NULL,NULL,'[]','{}');
INSERT INTO "banking_audit" VALUES('af2f9de95f454e99b7a6b491b6efa93e','alice','SYNTHETIC_FAILURE','fixture','SYNTHETIC',NULL,NULL,'2031-03-14');
INSERT INTO "audit_metadata" VALUES('af2f9de95f454e99b7a6b491b6efa93e','192.0.2.10','FAILURE',NULL,NULL,NULL);
INSERT INTO "login_attempts" VALUES('baseline-login','alice',1,'FAILURE','password','192.0.2.10','synthetic');
INSERT INTO "identity_audit" VALUES('baseline-identity','alice','SYNTHETIC',1);
INSERT INTO "evidence_links" VALUES('banking_audit',1,'af2f9de95f454e99b7a6b491b6efa93e','e06e8a99475fb2b52ec150f95d6629ff522e3fbbad58d1045e4b0371a162a8b4');
INSERT INTO "evidence_links" VALUES('security_events',1,'baseline-event','f296d300181046ff12dcd8a3458fafb14876e4c529239dff98f34486c08624e3');
CREATE TRIGGER evidence_security_events_DELETE
                BEFORE DELETE ON security_events BEGIN SELECT RAISE(ABORT,'Evidence is append-only'); END;
CREATE TRIGGER evidence_security_events_UPDATE
                BEFORE UPDATE ON security_events BEGIN SELECT RAISE(ABORT,'Evidence is append-only'); END;
CREATE TRIGGER evidence_security_events_duplicate BEFORE INSERT ON security_events
            WHEN EXISTS(SELECT 1 FROM security_events WHERE id=NEW.id) BEGIN SELECT RAISE(IGNORE); END;
CREATE TRIGGER seal_security_events AFTER INSERT ON security_events BEGIN
            INSERT INTO evidence_links SELECT 'security_events',COALESCE((SELECT MAX(seq) FROM evidence_links WHERE stream='security_events'),0)+1,
            NEW.id,evidence_mac('security_events',COALESCE((SELECT tag FROM evidence_links WHERE stream='security_events' ORDER BY seq DESC LIMIT 1),'0000000000000000000000000000000000000000000000000000000000000000'),NEW."id", NEW."created_at", NEW."run_id", NEW."request_id", NEW."user_id", NEW."config", NEW."model", NEW."event", NEW."tool", NEW."decision", NEW."rule_id", NEW."reason", NEW."source_ids_json", NEW."detail_json"); END;
CREATE TRIGGER banking_audit_no_delete BEFORE DELETE ON banking_audit
                             BEGIN SELECT RAISE(ABORT,'IMMUTABLE'); END;
CREATE TRIGGER banking_audit_no_replace BEFORE INSERT ON banking_audit
                         WHEN EXISTS(SELECT 1 FROM banking_audit WHERE id=NEW.id)
                         BEGIN SELECT RAISE(ABORT,'IMMUTABLE'); END;
CREATE TRIGGER banking_audit_no_update BEFORE UPDATE ON banking_audit
                             BEGIN SELECT RAISE(ABORT,'IMMUTABLE'); END;
CREATE TRIGGER immutable_banking_audit_DELETE BEFORE DELETE ON banking_audit
                BEGIN SELECT RAISE(ABORT,'Audit records are append-only'); END;
CREATE TRIGGER immutable_banking_audit_UPDATE BEFORE UPDATE ON banking_audit
                BEGIN SELECT RAISE(ABORT,'Audit records are append-only'); END;
CREATE TRIGGER immutable_banking_audit_replace BEFORE INSERT ON banking_audit
            WHEN EXISTS(SELECT 1 FROM banking_audit WHERE id=NEW.id)
            BEGIN SELECT RAISE(ABORT,'Audit records are append-only'); END;
CREATE TRIGGER seal_banking_audit AFTER INSERT ON banking_audit BEGIN
            INSERT INTO evidence_links SELECT 'banking_audit',COALESCE((SELECT MAX(seq) FROM evidence_links WHERE stream='banking_audit'),0)+1,
            NEW.id,evidence_mac('banking_audit',COALESCE((SELECT tag FROM evidence_links WHERE stream='banking_audit' ORDER BY seq DESC LIMIT 1),'0000000000000000000000000000000000000000000000000000000000000000'),NEW."id", NEW."owner_id", NEW."action", NEW."resource_id", NEW."reason_code", NEW."before_balance_vnd", NEW."after_balance_vnd", NEW."created_at"); END;
CREATE TRIGGER immutable_audit_metadata_DELETE BEFORE DELETE ON audit_metadata
                BEGIN SELECT RAISE(ABORT,'Audit records are append-only'); END;
CREATE TRIGGER immutable_audit_metadata_UPDATE BEFORE UPDATE ON audit_metadata
                BEGIN SELECT RAISE(ABORT,'Audit records are append-only'); END;
CREATE TRIGGER immutable_audit_metadata_replace BEFORE INSERT ON audit_metadata
            WHEN EXISTS(SELECT 1 FROM audit_metadata WHERE id=NEW.id)
            BEGIN SELECT RAISE(ABORT,'Audit records are append-only'); END;
CREATE TRIGGER evidence_login_attempts_DELETE
                BEFORE DELETE ON login_attempts BEGIN SELECT RAISE(ABORT,'Evidence is append-only'); END;
CREATE TRIGGER evidence_login_attempts_UPDATE
                BEFORE UPDATE ON login_attempts BEGIN SELECT RAISE(ABORT,'Evidence is append-only'); END;
CREATE TRIGGER evidence_login_attempts_duplicate BEFORE INSERT ON login_attempts
            WHEN EXISTS(SELECT 1 FROM login_attempts WHERE id=NEW.id) BEGIN SELECT RAISE(IGNORE); END;
CREATE TRIGGER evidence_identity_audit_DELETE
                BEFORE DELETE ON identity_audit BEGIN SELECT RAISE(ABORT,'Evidence is append-only'); END;
CREATE TRIGGER evidence_identity_audit_UPDATE
                BEFORE UPDATE ON identity_audit BEGIN SELECT RAISE(ABORT,'Evidence is append-only'); END;
CREATE TRIGGER evidence_identity_audit_duplicate BEFORE INSERT ON identity_audit
            WHEN EXISTS(SELECT 1 FROM identity_audit WHERE id=NEW.id) BEGIN SELECT RAISE(IGNORE); END;
CREATE TRIGGER sealed_DELETE BEFORE DELETE ON evidence_links BEGIN SELECT RAISE(ABORT,'Immutable chain'); END;
CREATE TRIGGER sealed_UPDATE BEFORE UPDATE ON evidence_links BEGIN SELECT RAISE(ABORT,'Immutable chain'); END;
CREATE TRIGGER sealed_replace BEFORE INSERT ON evidence_links WHEN EXISTS(
        SELECT 1 FROM evidence_links WHERE stream=NEW.stream AND (seq=NEW.seq OR record_id=NEW.record_id))
        BEGIN SELECT RAISE(ABORT,'Duplicate evidence link'); END;
CREATE TABLE savings_events (id TEXT PRIMARY KEY, savings_id TEXT NOT NULL REFERENCES savings(id),
            kind TEXT NOT NULL, amount_vnd INTEGER NOT NULL, transaction_id TEXT NOT NULL REFERENCES transactions(id), created_at TEXT NOT NULL);
CREATE TRIGGER evidence_savings_events_DELETE
                BEFORE DELETE ON savings_events BEGIN SELECT RAISE(ABORT,'Evidence is append-only'); END;
CREATE TRIGGER evidence_savings_events_UPDATE
                BEFORE UPDATE ON savings_events BEGIN SELECT RAISE(ABORT,'Evidence is append-only'); END;
CREATE TRIGGER evidence_savings_events_duplicate BEFORE INSERT ON savings_events
            WHEN EXISTS(SELECT 1 FROM savings_events WHERE id=NEW.id) BEGIN SELECT RAISE(IGNORE); END;
CREATE TRIGGER savings_events_no_delete BEFORE DELETE ON savings_events
                BEGIN SELECT RAISE(ABORT,'IMMUTABLE'); END;
CREATE TRIGGER savings_events_no_replace BEFORE INSERT ON savings_events
            WHEN EXISTS(SELECT 1 FROM savings_events WHERE id=NEW.id)
            BEGIN SELECT RAISE(ABORT,'IMMUTABLE'); END;
CREATE TRIGGER savings_events_no_update BEFORE UPDATE ON savings_events
                BEGIN SELECT RAISE(ABORT,'IMMUTABLE'); END;
