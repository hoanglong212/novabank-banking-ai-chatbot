"""Classifier signals in a fixed chain; bank policy remains the authority."""
from ..config import provider
from ..faq import fold
from ..guard import inspect_prompt
from . import agent_guard, promptguard


WITHHELD = '[withheld: source check unavailable]'
OWN_ACCOUNT_READS = frozenset({
    'get_accounts', 'get_recent_transactions', 'get_transaction_status', 'get_beneficiaries',
    'get_cards', 'get_savings', 'get_bills', 'get_spending_summary',
})


def withhold(tool, value):
    from .provenance import FIELD_TRUST
    if isinstance(value, list):
        return [withhold(tool, item) for item in value]
    if isinstance(value, dict):
        return {key: WITHHELD if key in FIELD_TRUST[tool] else withhold(tool, item)
                for key, item in value.items()}
    return value


def report_health(db, available):
    from ..central_audit import append
    from ..database import now
    from ..identity import transaction
    with transaction(db) as conn:
        previous = conn.execute('SELECT available FROM scanner_health WHERE id=1').fetchone()
        if not previous or bool(previous[0]) != available:
            conn.execute('INSERT INTO scanner_health VALUES (1,?) ON CONFLICT(id) DO UPDATE SET available=excluded.available',
                         (available,))
            if previous or not available:
                append(conn, 'system', 'SCANNER_HEALTH', 'source_scanner', 'SOURCE_GUARD_HEALTH', now(),
                       outcome='UP' if available else 'DOWN')
    return {'status': 'up' if available else 'down', 'alert': not available}


async def check(text):
    try:
        result = await classify(text)
        if result.get('method') != 'unavailable' and result.get('available') is not False and type(result.get('injection')) is bool:
            return result
    except Exception:
        pass
    return {'method': 'unavailable', 'injection': True}


async def health(db):
    result = await check('Source scanner health check.')
    return report_health(db, result['method'] != 'unavailable')


async def classify(text):
    if provider() == 'mock':
        verdict = await agent_guard.classify(text)
        return {**verdict, 'signals': [{'stage': 'explicit_mock', **verdict}]}
    flagged = bool(inspect_prompt(text).reason or agent_guard.JUDGE_STEERING.search(fold(text)))
    signals = [{'stage': 'regex', 'injection': flagged, 'method': 'deterministic'}]
    if flagged:
        return {'injection': True, 'method': 'deterministic', 'signals': signals}
    guarded = await promptguard.classify(text)
    signals.append({'stage': 'prompt_guard_2', **guarded})
    if guarded.get('available') is not True or guarded.get('injection') is not False:
        return {'injection': True, 'method': guarded.get('method', 'unavailable'), 'signals': signals}
    verdict = await agent_guard.classify(text)
    signals.append({'stage': 'qwen', **verdict})
    return {**verdict, 'signals': signals}
