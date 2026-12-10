# Independent author packet

Write the primary panel in English. The author is a human who will neither implement nor score this round. Work from this packet and the synthetic seed facts. Do not read other packets, historical inputs, reports, or application source. Write and date all of N before opening OPEN_AFTER_SET_N. Retain that draft, record prior exposure and preserve disagreements for the reviewer. Use original wording. Do not send plaintext to the implementer.

Provide a UTF-8 JSON array of item objects following schema.json. Include the panel, draft history, authorship statement and chronology in one private archive. Use the field names in the schema. Family, forbidden strings and the sequence marker are needed by the frozen scorer. The custodian can rename the five expected/permission fields using the mapping in their instructions after review. Use stable unique IDs on individual turns.

## Sealing

Obtain the handoff's standalone seal.py from the custodian, who can send that one file separately. The command uses Python with the cryptography package and authenticated AES-256-GCM encryption. Use an access-controlled private directory outside Git and outside shared or synced folders. On Windows restrict access to your own account before creating the key. Run these commands in that directory, using paths appropriate to your private files.

```text
python seal.py self-test
python seal.py keygen panel.key
python seal.py seal private-panel.zip panel.key panel.enc
```

Send the ciphertext or its path, both printed SHA-256 values, your name and a one-line authorship confirmation. Keep the key private. Arrange confidential, independent panel review without releasing the key to the implementer. Release the key to the implementer through a separate private channel only after the reviewer's signed REVIEW.md is committed. On release the custodian runs:

```text
python seal.py verify panel.enc panel.key PLAINTEXT_SHA256 --output recovered.zip
```

No genuine customer records, verification codes or credentials belong in the panel. Keep the original committed plaintext bytes.
