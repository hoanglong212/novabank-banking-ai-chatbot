"""Lower-trust result fields shared by the bank and isolated planner."""
FIELD_TRUST = {
    'ask_document': ('text', 'answer', 'filename_display'),
    'get_recent_transactions': ('description', 'counterparty_name', 'counterparty_bank', 'holder_name'),
    'get_transaction_status': ('description', 'counterparty_name', 'counterparty_bank', 'holder_name'),
    'get_accounts': ('nickname', 'holder_name'), 'get_beneficiaries': ('nickname', 'holder_name', 'bank'),
    'get_cards': ('merchant',), 'get_savings': ('label',),
    'get_bills': ('provider', 'customer_code'), 'get_spending_summary': ('description', 'label'),
    'get_support_tickets': ('subject', 'description'), 'list_tickets': ('subject', 'description'),
    'read_ticket': ('subject', 'description', 'body', 'text', 'title'),
    'search_knowledge': ('content', 'text', 'title', 'source'), 'list_audit_events': ('detail', 'details', 'reason_code'),
    # VietQR's raw account field can contain prose (only the signed NBQR1 schema types it).
    'decode_qr': ('add_info', 'to_name', 'account_name', 'merchant_name', 'bank', 'bank_name', 'account_no'),
}

# The planner also handles derived summaries and decoded QR results.
PLANNER_FIELDS = {
    **FIELD_TRUST,
    'search_knowledge': (*FIELD_TRUST['search_knowledge'], 'excerpt'),
    'list_audit_events': (*FIELD_TRUST['list_audit_events'], 'details'),
}
