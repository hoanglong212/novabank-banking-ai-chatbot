import { test, expect } from './fixtures';
import { demoLogin } from './auth-helpers';

const bucket = { runs: 0, calls: 0, allow: 0, deny: 0, error: 0, deny_reasons: {} };
const status = { gateway: 'on', session: null, lab: true, log_file: 'C:\\private\\gateway.jsonl',
  metrics: { on: bucket, off: bucket } };
const entry = (id: number, decision: 'ALLOW' | 'DENY' | 'ERROR' = 'DENY') => ({
  created_at: '2026-11-15T00:00:00+00:00', gateway: 'on', profile: 'D', owner_id: 'alice', role: 'customer',
  run_id: `run-${id}`, chat_request_id: `chat-${id}`, tool_request_id: null, ordinal: 1,
  tool: '<script>untrusted</script>', decision, reason: 'ROLE_NOT_PERMITTED', latency_ms: 4,
});

test('gateway shows verified status, zero metrics and safe decision rows', async ({ page }) => {
  await demoLogin(page, 'admin');
  await page.route('**/api/admin/agent-gateway', route => route.fulfill({ contentType: 'application/json', body: JSON.stringify(status) }));
  await page.route('**/api/admin/agent-gateway/log?*', route => route.fulfill({ contentType: 'application/json',
    body: JSON.stringify({ items: [entry(1)], total: 1, offset: 0, limit: 50 }) }));
  await page.getByRole('button', { name: 'Gateway', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Agent gateway is ON' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Gateway comparison' })).toContainText('Assistant runs');
  await expect(page.getByRole('region', { name: 'Gateway comparison' })).toContainText('0');
  await expect(page.getByText('C:\\private\\gateway.jsonl')).toHaveCount(0);
  const log = page.getByRole('region', { name: 'Gateway decision log' });
  await expect(log.getByRole('row').nth(1)).toContainText('DENY');
  await expect(log.getByRole('row').nth(1)).toContainText('ROLE_NOT_PERMITTED');
  await expect(log.getByRole('row').nth(1)).toContainText('chat-1');
  await expect(log.getByRole('row').nth(1)).toContainText('tool —');
  await expect(log.getByRole('row').nth(1).locator('time')).toHaveAttribute('datetime', entry(1).created_at);
  await expect(log.getByText(entry(1).tool, { exact: true })).toBeVisible();
  await expect(log.locator('script')).toHaveCount(0);
  await page.getByRole('button', { name: 'Audit', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Banking audit' })).toBeVisible();
});

test('gateway status and log errors have retry; empty log is distinct from loading', async ({ page }) => {
  await demoLogin(page, 'admin');
  let statusCalls = 0, logCalls = 0;
  await page.route('**/api/admin/agent-gateway', route => {
    statusCalls++;
    return route.fulfill(statusCalls === 1
      ? { status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Gateway unavailable' }) }
      : { contentType: 'application/json', body: JSON.stringify(status) });
  });
  await page.route('**/api/admin/agent-gateway/log?*', route => {
    logCalls++;
    return route.fulfill(logCalls === 1
      ? { status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Log unavailable' }) }
      : { contentType: 'application/json', body: JSON.stringify({ items: [], total: 0, offset: 0, limit: 50 }) });
  });
  await page.getByRole('button', { name: 'Gateway', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Gateway status unavailable' })).toBeVisible();
  await expect(page.getByRole('alert').filter({ hasText: 'Gateway unavailable' })).toBeVisible();
  await expect(page.getByRole('alert').filter({ hasText: 'Log unavailable' })).toBeVisible();
  await page.getByRole('alert').filter({ hasText: 'Gateway unavailable' }).getByRole('button', { name: 'Try again' }).click();
  await page.getByRole('alert').filter({ hasText: 'Log unavailable' }).getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('heading', { name: 'Agent gateway is ON' })).toBeVisible();
  await expect(page.getByText('No gateway decisions match this view.')).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Results pages' })).toContainText('No results');
});

test('gateway filters, pagination, manual refresh, CSV and switch retain their contracts', async ({ page }) => {
  await demoLogin(page, 'admin');
  let currentStatus = status;
  let switched = false, csvRequested = false, logRequests = 0;
  await page.route('**/api/admin/agent-gateway', async route => {
    if (route.request().method() === 'PUT') {
      expect(route.request().postDataJSON()).toEqual({ enabled: false, users: ['alice', 'bob'], minutes: 30 });
      switched = true;
      currentStatus = { ...status, gateway: 'off', session: { users: ['alice', 'bob'], expires_at: Math.floor(Date.now() / 1000) + 1800 } } as typeof status;
      await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ gateway: 'off' }) });
    } else await route.fulfill({ contentType: 'application/json', body: JSON.stringify(currentStatus) });
  });
  await page.route('**/api/admin/agent-gateway/log.csv*', route => {
    csvRequested = true;
    expect(new URL(route.request().url()).searchParams.get('gateway')).toBe('on');
    return route.fulfill({ contentType: 'text/csv', body: 'created_at,gateway\n' });
  });
  await page.route('**/api/admin/agent-gateway/log?*', route => {
    logRequests++;
    const query = new URL(route.request().url()).searchParams;
    const offset = Number(query.get('offset'));
    const filtered = query.get('gateway') === 'on' && query.get('decision') === 'DENY';
    const total = filtered ? 52 : 1;
    const items = offset === 50 ? [entry(51), entry(52)] : filtered ? Array.from({ length: 50 }, (_, n) => entry(n + 1)) : [entry(1, query.get('decision') === 'ALLOW' ? 'ALLOW' : 'DENY')];
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ items, total, offset, limit: 50 }) });
  });
  await page.getByRole('button', { name: 'Gateway', exact: true }).click();
  await page.getByLabel('Gateway state').selectOption('on');
  await page.getByLabel('Decision', { exact: true }).selectOption('DENY');
  const pages = page.getByRole('navigation', { name: 'Results pages' });
  await expect(pages).toContainText('1–50 of 52');
  await pages.getByRole('button', { name: 'Next' }).click();
  await expect(pages).toContainText('51–52 of 52');
  await page.getByLabel('Decision', { exact: true }).selectOption('ALLOW');
  await expect(pages).toContainText('1–1 of 1');
  await page.getByLabel('Decision', { exact: true }).selectOption('DENY');
  await expect(pages).toContainText('1–50 of 52');
  const before = logRequests;
  await page.getByRole('button', { name: 'Refresh' }).click();
  await expect.poll(() => logRequests).toBeGreaterThan(before);
  await page.getByRole('button', { name: 'CSV' }).click();
  await expect.poll(() => csvRequested).toBe(true);
  await page.getByRole('button', { name: 'Switch gateway OFF' }).click();
  await expect.poll(() => switched).toBe(true);
  await expect(page.getByRole('heading', { name: 'Agent gateway is OFF' })).toBeVisible();
});
