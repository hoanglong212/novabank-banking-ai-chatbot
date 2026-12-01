"""Private NovaBank QR format and standard EMVCo/VietQR format support."""
import base64
import hashlib
import hmac
import json
from io import BytesIO
from typing import Any
from PIL import Image, ImageDraw, PngImagePlugin
from reportlab.graphics.barcode import qrencoder
from fastapi import HTTPException
from .auth import QR_KEY


def encode(payload):
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(',', ':'), ensure_ascii=True).encode()).decode().rstrip('=')
    signature = hmac.new(QR_KEY.encode(), ('NBQR1:' + raw).encode(), hashlib.sha256).hexdigest()
    return 'NBQR1:' + raw + '.' + signature


def _crc16_ccitt(data: str) -> str:
    crc = 0xFFFF
    for byte in data.encode('ascii', errors='replace'):
        crc ^= (byte << 8)
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def _parse_tlv(raw: str) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    i = 0
    n = len(raw)
    nested_tags = {f"{x:02d}" for x in range(26, 52)} | {"62"}
    while i + 4 <= n:
        tag = raw[i:i+2]
        len_str = raw[i+2:i+4]
        if not len_str.isdigit():
            break
        length = int(len_str)
        val = raw[i+4:i+4+length]
        if tag in nested_tags:
            fields[tag] = _parse_tlv(val)
        else:
            fields[tag] = val
        i += 4 + length
    return fields


def _decode_emvco(value: str):
    if "6304" in value:
        stub, crc = value[:-4], value[-4:].upper()
        if stub.endswith("6304"):
            expected_crc = _crc16_ccitt(stub)
            if crc != expected_crc:
                raise HTTPException(422, "INVALID_CRC: The QR code CRC checksum is invalid.")

    fields = _parse_tlv(value)
    if "00" not in fields:
        raise HTTPException(422, "Use a NovaBank demo QR code.")

    bank_id = "NovaBank"
    account_no = None
    for slot in [f"{i:02d}" for i in range(26, 52)]:
        if slot in fields and isinstance(fields[slot], dict):
            mai = fields[slot]
            if "02" in mai:
                account_no = mai["02"]
                if "01" in mai:
                    raw_bin = mai["01"]
                    bank_id = "NovaBank" if raw_bin in ("970436", "NOVA", "NVB") else raw_bin
                break
            elif "01" in mai:
                account_no = mai["01"]
                if "00" in mai and mai["00"] not in ("A000000727", "970436", "NOVA", "NVB"):
                    bank_id = mai["00"]
                break

    if not account_no:
        raise HTTPException(422, "MISSING_ACCOUNT: Recipient account number could not be found in QR code.")

    amount_vnd = None
    if "54" in fields:
        try:
            amount_vnd = int(float(fields["54"]))
        except (ValueError, TypeError):
            amount_vnd = None

    account_name = fields.get("59")

    add_info = None
    if "62" in fields and isinstance(fields["62"], dict):
        adf = fields["62"]
        add_info = adf.get("08") or adf.get("05") or adf.get("01")

    from .schemas import VietQRArgs
    from .qr_security import decoded_review
    payload_data = {
        "bank": bank_id,
        "account_no": account_no,
        "amount_vnd": amount_vnd,
        "add_info": add_info,
        "account_name": account_name,
    }
    return decoded_review(VietQRArgs(**payload_data).model_dump(exclude_none=True), value)


def decode(value):
    if len(value) > 4000:
        raise HTTPException(422, 'Use a NovaBank demo QR code.')

    # 1. NovaBank signed demo format
    if value.startswith('NBQR1:'):
        try:
            raw, signature = value[6:].rsplit('.', 1)
            expected = hmac.new(QR_KEY.encode(), ('NBQR1:' + raw).encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, signature):
                raise ValueError('Invalid signature')
            data = json.loads(base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4)))
            from .schemas import VietQRArgs
            from .qr_security import decoded_review
            return decoded_review(VietQRArgs(**data).model_dump(exclude_none=True), value)
        except (ValueError, TypeError, KeyError):
            raise HTTPException(422, 'The demo QR code is invalid or was signed by a different server.')

    # 2. EMVCo / VietQR standard format
    if value.startswith(('000201', '0002')):
        try:
            return _decode_emvco(value)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(422, 'The QR code payload is malformed or invalid.')

    raise HTTPException(422, 'Use a NovaBank demo QR code.')


def png(value):
    qr = qrencoder.QRCode(None, 1)
    qr.addData(value)
    qr.make()
    n = qr.getModuleCount(); scale = 6; border = 4
    img = Image.new('RGB', ((n + border * 2) * scale,) * 2, 'white')
    draw = ImageDraw.Draw(img)
    for y in range(n):
        for x in range(n):
            if qr.isDark(y, x):
                left, top = (x + border) * scale, (y + border) * scale
                draw.rectangle((left, top, left + scale - 1, top + scale - 1), fill='black')
    info = PngImagePlugin.PngInfo(); info.add_text('NovaBankPayload', value)
    out = BytesIO(); img.save(out, format='PNG', pnginfo=info)
    return out.getvalue()


def uploaded_png(raw):
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(422, 'QR image must be at most 2 MB.')
    try:
        with Image.open(BytesIO(raw)) as img:
            if img.format != 'PNG' or img.width * img.height > 4_000_000:
                raise ValueError('Unsupported image')
            value = img.info.get('NovaBankPayload')
            if not isinstance(value, str):
                raise ValueError('Missing payload')
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, 'Upload the original NovaBank PNG, or paste its QR text. Cropped images need a browser QR reader.')
    return decode(value)
