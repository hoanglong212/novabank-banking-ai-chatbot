import { test, expect } from './fixtures';
import { demoLogin } from './auth-helpers';

const event = (id: number) => ({
  id: `audit-${id}`, owner_id: 'alice', action: 'ACCOUNT_STATUS',
  resource_id: `ACC-${id}`, reason_code: '<script>reason</script>',
  before_balance_vnd: null, after_balance_vnd: null,
  created_at: '2026-11-15T00:00:00+00:00',
});

test('authorized audit displays verified fields safely and preserves navigation', async ({ page }) => {
  await demoLogin(page, 'admin');
  await page.route('**/api/admin/audit?*', route => route.fulfill({ contentType: 'application/json',
    body: JSON.stringify({ items: [event(1)], total: 1, offset: 0, limit: 50 }) }));
  await page.getByRole('button', { name: 'Audit', exact: true }).click();
  const table = page.getByRole('region', { name: 'Banking audit entries' });
  await expect(table.getByRole('columnheader')).toHaveText(['Time', 'Action', 'Owner ID', 'Resource ID', 'Reason code']);
  await expect(table.getByRole('row').nth(1)).toContainText('ACCOUNT STATUS');
  await expect(table.getByRole('row').nth(1)).toContainText('alice');
  await expect(table.getByRole('row').nth(1)).toContainText('ACC-1');
  await expect(table.getByRole('row').nth(1)).toContainText(event(1).reason_code);
  await expect(table.getByRole('row').nth(1).locator('time')).toHaveAttribute('datetime', event(1).created_at);
  await expect(table.locator('script')).toHaveCount(0);
  await expect(page.getByRole('navigation', { name: 'Results pages' })).toContainText('1–1 of 1');
  await page.getByRole('button', { name: 'Quarantine', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Quarantined sources' })).toBeVisible();
  await page.getByRole('button', { name: 'Overview', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Operations', exact: true })).toBeVisible();
});

test('audit loading, error, retry and empty state', async ({ page }) => {
  await demoLogin(page, 'admin');
  let releaseFirst: () => void = () => {};
  const first = new Promise<void>(resolve => { releaseFirst = resolve; });
  let calls = 0;
  await page.route('**/api/admin/audit?*', async route => {
    calls++;
    if (calls === 1) {
      await first;
      await route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Audit unavailable' }) });
    } else {
      await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ items: [], total: 0, offset: 0, limit: 50 }) });
    }
  });
  await page.getByRole('button', { name: 'Audit', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Loading' })).toBeVisible();
  releaseFirst();
  await expect(page.getByRole('alert')).toContainText('Audit unavailable');
  await expect(page.getByRole('region', { name: 'Banking audit entries' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText('No banking audit entries on this page.')).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Results pages' })).toContainText('No results');
  await expect(page.getByRole('button', { name: 'Previous' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Next' })).toBeDisabled();
});

test('audit uses server pagination and hides stale page while loading', async ({ page }) => {
  await demoLogin(page, 'admin');
  let releaseSecond: () => void = () => {};
  const second = new Promise<void>(resolve => { releaseSecond = resolve; });
  let secondCalls = 0;
  await page.route('**/api/admin/audit?*', async route => {
    const offset = Number(new URL(route.request().url()).searchParams.get('offset'));
    if (offset === 50) {
      secondCalls++;
      if (secondCalls === 1) await second;
    }
    const items = offset === 0 ? Array.from({ length: 50 }, (_, n) => event(n + 1)) : [event(51), event(52)];
    await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ items, total: 52, offset, limit: 50 }) });
  });
  await page.getByRole('button', { name: 'Audit', exact: true }).click();
  const pagination = page.getByRole('navigation', { name: 'Results pages' });
  await expect(pagination).toContainText('1–50 of 52');
  await expect(pagination.getByRole('button', { name: 'Previous' })).toBeDisabled();
  await pagination.getByRole('button', { name: 'Next' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Loading' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Banking audit entries' })).toHaveCount(0);
  releaseSecond();
  await expect(pagination).toContainText('51–52 of 52');
  await expect(pagination.getByRole('button', { name: 'Next' })).toBeDisabled();
  await pagination.getByRole('button', { name: 'Previous' }).click();
  await expect(pagination).toContainText('1–50 of 52');
  await expect(pagination.getByRole('button', { name: 'Previous' })).toBeDisabled();
});

test('late audit response does not replace a newer tab request', async ({ page }) => {
  await demoLogin(page, 'admin');
  let releaseFirst: () => void = () => {};
  const pending = new Promise<void>(resolve => { releaseFirst = resolve; });
  let calls = 0;
  await page.route('**/api/admin/audit?*', async route => {
    const call = ++calls;
    if (call === 1) await pending;
    await route.fulfill({ contentType: 'application/json', body: JSON.stringify({
      items: [event(call)], total: 1, offset: 0, limit: 50,
    }) });
  });
  await page.getByRole('button', { name: 'Audit', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Loading' })).toBeVisible();
  await page.getByRole('button', { name: 'Overview', exact: true }).click();
  await page.getByRole('button', { name: 'Audit', exact: true }).click();
  await expect(page.getByText('ACC-2', { exact: true })).toBeVisible();
  releaseFirst();
  await expect(page.getByText('ACC-1', { exact: true })).toHaveCount(0);
});
