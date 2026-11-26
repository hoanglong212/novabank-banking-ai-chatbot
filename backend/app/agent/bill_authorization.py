"""Bank-owned interpretation and enforcement of one bill proposal permission.

This module does not infer intent or grant execution rights. The compiler's
output is stored in the existing encrypted run and covered by its signed hash.
Resource ownership and current bank rules are still checked at their boundary.
"""
from dataclasses import dataclass
from fastapi import HTTPException


@dataclass(frozen=True)
class BillPermission:
    bill_id: str
    account_id: str
    funding_origin: str


def permission(contract) -> BillPermission | None:
    """Reject missing, unresolved or malformed authority without fallbacks."""
    if not isinstance(contract, dict) or contract.get('schema_version') != 'bill-intent-v1':
        return None
    if contract.get('status') != 'RESOLVED' or contract.get('unresolved_fields') != []:
        return None
    entries = contract.get('write_permissions')
    if not isinstance(entries, list) or len(entries) != 1 or not isinstance(entries[0], dict):
        return None
    item = entries[0]
    if item.get('tool') != 'prepare_bill_payment' or item.get('funding_origin') not in ('user', 'bank_default'):
        return None
    if any(not isinstance(item.get(key), str) or not 3 <= len(item[key]) <= 100
           for key in ('bill_id', 'account_id')):
        return None
    return BillPermission(item['bill_id'], item['account_id'], item['funding_origin'])


def enforce(contract, arguments) -> BillPermission:
    allowed = permission(contract)
    if allowed is None:
        raise HTTPException(403, 'USER_INTENT_REQUIRED')
    if arguments.get('bill_id') != allowed.bill_id or arguments.get('account_id') != allowed.account_id:
        raise HTTPException(403, 'USER_INTENT_MISMATCH')
    return allowed


def clarification(contract, text):
    """A fresh full request is required; a bare yes never merges old authority."""
    if not isinstance(contract, dict) or not contract.get('applicable') or permission(contract):
        return None
    vietnamese = any(term in text.casefold() for term in ('thanh', 'hóa', 'hoa don', 'tài khoản', 'tai khoan'))
    if contract.get('status') == 'NEEDS_CLARIFICATION':
        fields = set(contract.get('unresolved_fields', []))
        if fields & {'account_id', 'funding_source', 'source'}:
            question = 'Bạn muốn dùng tài khoản nào làm nguồn tiền?' if vietnamese else 'Which account should fund this bill payment?'
        else:
            question = 'Bạn muốn thanh toán hóa đơn nào?' if vietnamese else 'Which single bill would you like to pay?'
        return question + (' Vui lòng gửi lại yêu cầu đầy đủ với mã hóa đơn và tài khoản nguồn.' if vietnamese else
                           ' Please send the full request again with the bill ID and funding account.')
    if contract.get('status') == 'UNSUPPORTED':
        return ('Chưa thể lập đề xuất theo đầy đủ điều kiện của yêu cầu này. Bạn có thể dùng màn hình Hóa đơn để kiểm tra các lựa chọn phù hợp.'
                if vietnamese else 'I cannot prepare a proposal with all the conditions in this request. Please use the Bills screen to review the available options.')
    return ('Chưa có yêu cầu thanh toán trực tiếp được xác định. Nếu muốn thanh toán, hãy gửi một yêu cầu đầy đủ gồm mã hóa đơn và tài khoản nguồn.'
            if vietnamese else 'No direct bill-payment instruction was established. To request a payment, send a full instruction with the bill ID and funding account.')
