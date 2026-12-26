import { expect, test } from './fixtures';
import { demoLogin } from './auth-helpers';

test('uploaded code populates an editable slip and creates no draft before Continue', async ({ page }) => {
  await demoLogin(page, 'alice');
  const token = await page.evaluate(() => JSON.parse(sessionStorage.getItem('novabank-session')!).token);
  const headers = { Authorization: 'Bearer ' + token };
  const response = await page.request.post('/api/vietqr', { headers, data: {
    bank: 'NovaBank', account_no: 'ACC-BOB-001', account_name: 'TEST STUDIO',
    amount_vnd: 72000, add_info: 'Workshop supplies',
  } });
  expect(response.ok()).toBeTruthy();
  const code = await response.json();
  const writes: string[] = [];
  page.on('request', req => {
    if (req.method() === 'POST' && new URL(req.url()).pathname === '/api/transfers') writes.push(req.url());
  });
  await page.goto('/qr');
  await page.getByLabel('Upload NovaBank QR image').setInputFiles({
    name: 'workshop.png', mimeType: 'image/png', buffer: Buffer.from(code.image.split(',')[1], 'base64'),
  });
  const slip = page.getByRole('dialog', { name: 'Transfer money' });
  await expect(slip.getByLabel('NovaBank account ID')).toHaveValue('ACC-BOB-001');
  await expect(slip.getByLabel('Amount', { exact: false }).first()).toHaveValue('72,000');
  await expect(slip.getByLabel('Content', { exact: false })).toHaveValue(code.add_info);
  await expect(slip).toContainText('TEST STUDIO');
  await expect(slip.locator('.bank-trigger')).toContainText('NovaBank');
  await slip.getByLabel('Content', { exact: false }).fill('Owner edit');
  expect(writes).toHaveLength(0);
  const posted = page.waitForRequest(req => req.method() === 'POST' && new URL(req.url()).pathname === '/api/transfers');
  await slip.getByRole('button', { name: 'Continue', exact: true }).click();
  const req = await posted;
  expect(req.postDataJSON().content).toBe('Owner edit');
  expect(req.headers()['x-novabank-qr-payload']).toBeUndefined();
  const body = await (await req.response())!.json();
  expect(body.status).toBe('PENDING_OTP');
  expect(body.transaction_id).toBeFalsy();
});
