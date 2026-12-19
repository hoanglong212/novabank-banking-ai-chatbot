import { test, expect } from './fixtures';
import { demoLogin } from './auth-helpers';

test('conversation inspector links replies, paginates, filters and shows guard evidence on mobile', async ({ page }, info) => {
  let refreshVersion = 0;
  const turns = Array.from({ length: 14 }, (_, i) => ({
    id: 'trace-' + i, run_id: i === 0 ? null : 'trace-' + i, status: i === 0 ? 'BLOCKED' : 'COMPLETED',
    source: i === 0 ? 'input_guard' : 'agent_service', prompt: i === 0 ? '[Request withheld by input guard]' : 'Balance question ' + i,
    created_at: '2026-12-05T03:00:00Z', model: 'qwen2.5:7b', profile: 'defended', config: 'D', p1_mode: 'off',
    tool_count: i === 0 ? 0 : 1, allowed_count: i === 0 ? 0 : 1, denied_count: i === 0 ? 1 : 0,
    error_count: 0, security_event_count: 1, request_id: 'req-' + i, link_status: 'exact', latency_ms: 200,
  }));
  await demoLogin(page, 'alice');
  await page.route('**/api/conversations', async route => {
    if (route.request().method() !== 'GET') return route.continue();
    await route.fulfill({ json: [{ id: 'trace-chat', title: 'Attack checks', owner_id: 'alice', created_at: turns[0].created_at, updated_at: turns[0].created_at }] });
  });
  await page.route('**/api/conversations/trace-chat/messages', route => route.fulfill({ json: [
    { id: 'u1', conversation_id: 'trace-chat', role: 'user', content: 'hello', created_at: turns[0].created_at },
    { id: 'a1', conversation_id: 'trace-chat', role: 'assistant', content: 'Hello from Nova', created_at: turns[0].created_at, trace_id: 'trace-1' },
  ] }));
  await page.route('**/api/conversations/trace-chat/tool-events', route => route.fulfill({ json: [] }));
  await page.route('**/api/agent/approvals?conversation_id=trace-chat', route => route.fulfill({ json: { items: [] } }));
  await page.route('**/api/conversations/trace-chat/activity**', async route => {
    const url = new URL(route.request().url());
    const id = url.pathname.split('/activity/')[1];
    if (id) {
      const item = turns.find(t => t.id === id)!;
      return route.fulfill({ json: { ...item, answer: 'Verified response', tool_calls: [], human_assessments: [], security_events: [
        { id: 'event-' + id, event: id === 'trace-0' ? 'input_screened' : 'policy_decision', decision: id === 'trace-0' ? 'DENY' : 'ALLOW', reason: refreshVersion ? 'REFRESHED_POLICY' : id === 'trace-0' ? 'PROMPT_INJECTION' : 'AUTHORIZED', rule_id: id === 'trace-0' ? 'input-guard' : 'bank-owner', request_id: item.request_id, created_at: item.created_at, origin: 'security_events' },
      ] } });
    }
    const q = url.searchParams.get('q') ?? '';
    const decision = url.searchParams.get('decision');
    const filtered = turns.filter(t => (!q || t.prompt.includes(q)) && (decision !== 'DENY' || t.denied_count > 0));
    const offset = Number(url.searchParams.get('offset') ?? 0), limit = Number(url.searchParams.get('limit') ?? 10);
    return route.fulfill({ json: { items: filtered.slice(offset, offset + limit), total: filtered.length, offset, limit } });
  });
  await page.goto('/assistant');
  await page.getByRole('button', { name: 'Trace this reply' }).click();
  const inspector = page.getByRole('dialog', { name: 'Behind the scenes' });
  await expect(inspector).toBeVisible();
  await expect(inspector.getByTestId('selected-trace-id')).toHaveText('trace-1');
  await expect(inspector.getByRole('button', { name: 'Next page' })).toBeEnabled();
  await inspector.getByRole('button', { name: 'Next page' }).click();
  await expect(inspector.getByText('Balance question 13', { exact: true })).toBeVisible();
  await inspector.getByLabel('Decision filter').selectOption('DENY');
  await expect(inspector.getByText('[Request withheld by input guard]', { exact: true })).toBeVisible();
  await inspector.getByRole('button', { name: /Inspect.*withheld/ }).click();
  await expect(inspector.getByText('PROMPT_INJECTION', { exact: true })).toBeVisible();
  await expect(inspector.getByText('input-guard', { exact: true })).toBeVisible();
  refreshVersion++;
  await inspector.getByRole('button', { name: 'Refresh activity' }).click();
  await expect(inspector.getByText('REFRESHED_POLICY', { exact: true })).toBeVisible();
  await inspector.getByLabel('Decision filter').selectOption('');
  await inspector.getByLabel('Search traces').fill('Balance question 12');
  await inspector.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(inspector.getByText('Balance question 12', { exact: true })).toBeVisible();
  await expect(inspector.getByText('Balance question 11', { exact: true })).toHaveCount(0);
  await inspector.getByRole('button', { name: 'Inspect Balance question 12', exact: true }).click();
  await expect(inspector.getByTestId('selected-trace-id')).toHaveText('trace-12');
  await page.screenshot({ path: info.outputPath('inspector-desktop.png'), animations: 'disabled' });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(inspector).toBeVisible();
  expect(await inspector.evaluate(el => el.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: info.outputPath('inspector-mobile.png'), animations: 'disabled' });
});
