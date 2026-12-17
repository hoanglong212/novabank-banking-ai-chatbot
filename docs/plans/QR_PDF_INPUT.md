# NovaBank QR and PDF input

## Phase 1

- QR Pay accepts signed NovaBank codes through the existing payment review flow. A NAPAS VietQR code is parsed offline as TLV, including the final CRC-16/CCITT check. The parser looks up the bank BIN in the offline catalogue when a match is available. See the [NAPAS QR format specification](https://www.kiemtrabank.com/documents/QR_Format_T%26C_v1.5.2_EN_102022.pdf#page=25).
- The QR decode API returns a `vietqr_display` result with `payable: false` and names every returned field in `untrusted_fields`. The read-only card quotes the displayed values and renders them as text.
- A user can attach one PDF or PNG, JPEG or WebP QR image to a text message. The attachment uses the existing authenticated, bounded document upload with `display_only=true`. The server checks the file signature, returns filename, media type and size, and discards the bytes. The chat shows the filename and holds the attachment metadata in memory for the current browser session. The chat API receives only the text the user typed.

## Phase 2

- Decoded attachment values use the `user_attachment` provenance origin. Only a signed NBQR1 code with a valid bank HMAC can create a transfer draft from an attachment. The bank verifies the original payload and passes its recipient and signed amount to `transfers.prepare()` with `source_origin='qr'`. The standard transfer review and verification still apply.
- VietQR stays display-only with `payable: false`. PDF text and QR names and notes carry no authority to fill transfer arguments.
- Decoded text fields have individual display length limits. Those limits apply after decoding and do not alter the signed payload or the fields used to prepare the draft.
