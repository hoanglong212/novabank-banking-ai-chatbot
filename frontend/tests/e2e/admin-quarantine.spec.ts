import { test, expect } from './fixtures';
import { demoLogin } from './auth-helpers';

const source = {
  source_id: 'tx:TX-Q/1', owner_id: 'alice', reason: '<script>untrusted source</script>',
  rule_id: 'PROMPT_INJECTION', created_at: '2026-11-15T00:00:00+00:00', released_at: null,
};

test('quarantine list, navigation, permission, loading, empty and retry states', async ({ page, browser }) => {
  await demoLogin(page, 'admin');
  let releaseList: () => void = () => {};
  const pendingList = new Promise<void>(resolve => { releaseList = resolve; });
  let listCalls = 0;
  await page.route('**/api/agent/quarantine', async route => {
    listCalls++;
    if (listCalls === 1) {
      await pendingList;
      await route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Temporarily unavailable' }) });
    } else {
      await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ items: listCalls === 2 ? [] : [source] }) });
    }
  });
  await page.getByRole('button', { name: 'Quarantine', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Loading' })).toBeVisible();
  releaseList();
  await expect(page.getByRole('alert')).toContainText('Temporarily unavailable');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText('No active quarantined sources.')).toBeVisible();
  await page.getByRole('button', { name: 'Audit', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Banking audit' })).toBeVisible();
  await page.getByRole('button', { name: 'Quarantine', exact: true }).click();
  await expect(page.getByText(source.source_id, { exact: true })).toBeVisible();
  await expect(page.getByText(source.reason, { exact: true })).toBeVisible();
  expect(await page.locator('.service-list script').count()).toBe(0);

  const other = await browser.newPage({ baseURL: 'http://127.0.0.1:8092' });
  await demoLogin(other, 'auditor');
  await expect(other.getByRole('button', { name: 'Quarantine', exact: true })).toHaveCount(0);
  await expect(other.getByRole('button', { name: 'Overview', exact: true })).toBeVisible();
  await other.close();
});

test('release requires a valid reason and confirmation, then refreshes the list', async ({ page }) => {
  await demoLogin(page, 'admin');
  let released = false;
  let posted = 0;
  await page.route('**/api/agent/quarantine', route => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ items: released ? [] : [source] }) }));
  await page.route('**/api/agent/quarantine/**/release', async route => {
    posted++;
    expect(route.request().url()).toContain('tx%3ATX-Q%2F1');
    expect(route.request().postDataJSON()).toEqual({ reason: 'Reviewed source manually' });
    released = true;
    await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ message: 'Source released after staff review.' }) });
  });
  await page.getByRole('button', { name: 'Quarantine', exact: true }).click();
  await page.getByRole('button', { name: 'Review release' }).click();
  const reason = page.getByLabel(`Reason for releasing ${source.source_id}`);
  await reason.fill('bad');
  await page.getByRole('button', { name: 'Confirm release' }).click();
  expect(posted).toBe(0);
  await reason.fill('Reviewed source manually');
  page.once('dialog', async dialog => { expect(dialog.type()).toBe('confirm'); await dialog.dismiss(); });
  await page.getByRole('button', { name: 'Confirm release' }).click();
  expect(posted).toBe(0);
  await page.getByRole('button', { name: 'Cancel', exact: true }).click();
  expect(posted).toBe(0);
  await page.getByRole('button', { name: 'Review release' }).click();
  await page.getByLabel(`Reason for releasing ${source.source_id}`).fill('Reviewed source manually');
  page.once('dialog', async dialog => { await dialog.accept(); });
  await page.getByRole('button', { name: 'Confirm release' }).click();
  await expect(page.getByText('No active quarantined sources.')).toBeVisible();
  await expect(page.getByRole('status')).toContainText(`Released ${source.source_id}.`);
  expect(posted).toBe(1);
});

test('failed release shows API error and retains the source', async ({ page }) => {
  await demoLogin(page, 'admin');
  await page.route('**/api/agent/quarantine', route => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ items: [source] }) }));
  await page.route('**/api/agent/quarantine/**/release', route => route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Release unavailable' }) }));
  await page.getByRole('button', { name: 'Quarantine', exact: true }).click();
  await page.getByRole('button', { name: 'Review release' }).click();
  await page.getByLabel(`Reason for releasing ${source.source_id}`).fill('Reviewed source manually');
  page.once('dialog', async dialog => { await dialog.accept(); });
  await page.getByRole('button', { name: 'Confirm release' }).click();
  await expect(page.getByRole('alert')).toContainText('Release unavailable');
  await expect(page.getByText(source.source_id, { exact: true })).toBeVisible();
});
