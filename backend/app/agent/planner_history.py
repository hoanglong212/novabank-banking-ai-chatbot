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
    """Carry only an eligible lookup from the immediately preceding turn."""
    row = conn.execute("""
        WITH previous AS (
            SELECT prior.id, prior.session_id, prior.config, prior.status, prior.completed_at,
                   current.session_id AS next_session, current.config AS next_config,
                   current.created_at AS next_start
            FROM agent_runs current JOIN agent_runs prior
              ON prior.owner_id = current.owner_id AND prior.conversation_id = current.conversation_id
            WHERE current.id = ? AND prior.rowid < current.rowid
            ORDER BY prior.rowid DESC LIMIT 1
        )
        SELECT c.name, c.decision FROM previous p JOIN agent_calls c ON c.run_id = p.id
        WHERE p.session_id = p.next_session AND p.config = p.next_config
          AND p.status = 'COMPLETED' AND p.completed_at <= p.next_start
          AND NOT EXISTS (SELECT 1 FROM security_events e WHERE e.run_id = p.id
                          AND e.event = 'output_filtered' AND e.decision = 'DENY')
        ORDER BY c.ordinal DESC LIMIT 1
    """, (run['id'],)).fetchone()
    messages = []
    if row and row[1] == 'ALLOW' and (topic := READ_TOPICS.get(row[0])):
        messages.append({'role': 'assistant', 'content': f'Previous bank lookup topic: {topic}.'})
    messages.append({'role': 'user', 'content': current_text})
    return messages
