import base64
import binascii
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from .dependencies import customer_user, get_db
from .auth import DemoPrincipal
from .security_events import emit
from .identity_schemas import IdentityInput
from .local_qr import decode, uploaded_png
from .vietqr_display import parse_vietqr

router = APIRouter(prefix='/api/qr', dependencies=[Depends(customer_user)])


class ScanInput(IdentityInput):
    payload: str | None = Field(default=None, max_length=4000)
    for_slip: bool = False
    image_base64: str | None = Field(default=None, max_length=2800000)


DISPLAY_LIMITS = {
    'bank_bin': 6, 'bank_name': 40, 'bank': 40, 'account_no': 34, 'amount': 13,
    'merchant_name': 50, 'account_name': 50, 'to_name': 50, 'add_info': 80,
}


def cap_display(fields):
    return {key: value[:DISPLAY_LIMITS[key] - 1] + '…'
            if key in DISPLAY_LIMITS and isinstance(value, str) and len(value) > DISPLAY_LIMITS[key]
            else value for key, value in fields.items()}


@router.post('/decode')
def scan(payload: ScanInput, user: DemoPrincipal = Depends(customer_user)):
    try:
        result = decode_input(payload)
    except HTTPException:
        with get_db().connect() as conn:
            emit(conn, 'qr_scanned', user_id=user.id, decision='DENY', reason='INVALID_OR_UNSAFE_QR', detail={'source_origin': 'qr'})
        raise
    with get_db().connect() as conn:
        if result.get('kind') == 'vietqr_display':
            emit(conn, 'qr_scanned', user_id=user.id, decision='ALLOW', reason='VIETQR_DISPLAY_ONLY', detail={'source_origin': 'qr'})
        else:
            emit(conn, 'qr_scanned', user_id=user.id, decision='ALLOW', reason='PAYMENT_DATA_ONLY', detail={'source_origin': 'qr', 'external_bank': result['qr_security']['external_bank']})
    if result.get('kind') == 'vietqr_display':
        return {**result, 'fields': cap_display(result['fields'])}
    return cap_display(result)


def decode_input(payload):
    if payload.payload and not payload.image_base64:
        if payload.payload.startswith('000201'):
            try:
                fields = parse_vietqr(payload.payload, for_slip=payload.for_slip)
            except ValueError:
                raise HTTPException(422, 'Invalid VietQR code.') from None
            from .qr_security import screen_slip_fields
            fields, omitted = screen_slip_fields(fields, 'merchant_name') if payload.for_slip else (fields, [])
            return {'kind': 'vietqr_display', 'payable': False, 'fields': fields,
                    **({'omitted_fields': omitted} if omitted else {}),
                    'untrusted_fields': list(fields)}
        return decode(payload.payload, slip=payload.for_slip)
    if payload.image_base64 and not payload.payload:
        try:
            data = base64.b64decode(payload.image_base64, validate=True)
        except (ValueError, binascii.Error):
            raise HTTPException(422, 'Invalid image encoding.')
        return uploaded_png(data)
    raise HTTPException(422, 'Provide either QR text or one original NovaBank PNG.')
