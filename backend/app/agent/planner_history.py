"""Project completed bank reads into a small, non-authorizing planner history."""

# Both the vocabulary and the rendered text are bank-owned. Do not select tool
# arguments, results, resource identifiers, document names or transcript text.
READ_TOPICS = {
    'get_account_balance': 'account balance',
    'get_accounts': 'accounts',
    'get_beneficiaries': 'saved recipients',
    'get_bills': 'bills',
    'get_cards': 'cards',
    'get_recent_transactions': 'recent transactions',
    'get_transaction_status': 'transaction status',
    'get_savings': 'savings',
    'get_spending_summary': 'spending',
    'get_support_tickets': 'support tickets',
    'get_transfer_limit': 'transfer limits',
    'ask_document': 'uploaded documents',
    'search_knowledge': 'bank information',
    'get_customer_summary': 'customer summary',
    'list_failed_transfers': 'failed transfers',
    'list_audit_events': 'audit events',
    'get_bank_overview': 'bank overview',
}


def planner_messages(conn, run, current_text):
    """Carry the last completed lookup topic within this session and conversation."""
    row = conn.execute("""
        SELECT c.name FROM agent_runs prior
        JOIN agent_calls c ON c.run_id = prior.id
        JOIN agent_runs current ON current.id = ?
        WHERE prior.owner_id = current.owner_id
          AND prior.session_id = current.session_id
          AND prior.conversation_id = current.conversation_id
          AND prior.config = current.config
          AND prior.rowid < current.rowid
          AND prior.status = 'COMPLETED'
          AND prior.completed_at <= current.created_at
          AND c.decision = 'ALLOW'
        ORDER BY prior.rowid DESC, c.ordinal DESC LIMIT 1
    """, (run['id'],)).fetchone()
    messages = []
    if row and (topic := READ_TOPICS.get(row[0])):
        messages.append({'role': 'assistant', 'content': f'Previous bank lookup topic: {topic}.'})
    messages.append({'role': 'user', 'content': current_text})
    return messages
