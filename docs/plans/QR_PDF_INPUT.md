# NovaBank QR and PDF input

## Phase 1

- QR Pay accepts signed NovaBank codes through the existing payment review flow. A NAPAS VietQR code is parsed offline as TLV, including the final CRC-16/CCITT check. The parser looks up the bank BIN in the offline catalogue when a match is available. See the [NAPAS QR format specification](https://www.kiemtrabank.com/documents/QR_Format_T%26C_v1.5.2_EN_102022.pdf#page=25).
- The QR decode API returns a `vietqr_display` result with `payable: false` and names every returned field in `untrusted_fields`. The read-only card quotes the displayed values and renders them as text.
- A user can attach one PDF or PNG, JPEG or WebP QR image to a text message. The attachment uses the existing authenticated, bounded document upload with `display_only=true`. The server checks the file signature, returns filename, media type and size, and discards the bytes. The chat shows the filename and holds the attachment metadata in memory for the current browser session. The chat API receives only the text the user typed.

## Phase 2

- Add the `user_attachment` origin in T4-bind.
- Add `decode_qr` in `FIELD_TRUST`.
- Provide the planner with references for untrusted fields.
- Add chat entry into `transfers.prepare()` with `source_origin`.
