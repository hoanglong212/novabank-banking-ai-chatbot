import { test, expect } from './fixtures';
import { demoLogin } from './auth-helpers';

test('bank source references and signed QR drafts render in separate customer views', async ({ page }, info) => {
  await demoLogin(page, 'alice');
  const token = await page.evaluate(() => JSON.parse(sessionStorage.getItem('novabank-session')!).token);
  const headers = { Authorization: 'Bearer ' + token };
  const conversation = await page.request.post('/api/conversations', {
    headers, data: { title: 'Review bank source data' },
  });
  expect(conversation.ok()).toBe(true);
  const { id } = await conversation.json();
  const grant = await page.request.post('/api/agent/runs', { headers, data: {
    conversation_id: id, content: 'Show my recent transaction descriptions.', profile: 'defended',
  } });
  expect(grant.ok()).toBe(true);
  const delegated = { Authorization: 'Bearer ' + (await grant.json()).delegated_token };
  const read = await page.request.post('/api/agent/tools', { headers: delegated, data: {
    name: 'get_recent_transactions', arguments: {},
  } });
  expect(read.ok()).toBe(true);
  const result = await read.json();
  expect(result.decision).toBe('ALLOW');
  const ref = result.result.items[0].description;
  expect(ref).toMatch(/^<REF_[A-P]{16}>$/);
  const completed = await page.request.post('/api/agent/finish', {
    headers: delegated, data: { answer: 'Description: ' + ref, latency_ms: 0 },
  });
  expect(completed.ok()).toBe(true);
  const references = (await completed.json()).message.bank_references;
  expect(references).toHaveLength(1);
  await page.reload();
  const nav = page.getByRole('navigation', { name: 'Main', exact: true });
  await nav.getByRole('button', { name: 'Assistant', exact: true }).click();
  await page.getByRole('button', { name: 'Conversation history', exact: true }).click();
  await page.getByRole('button', { name: 'Review bank source data', exact: true }).click();
  const block = page.getByRole('region', { name: 'Text copied from your records — not written by NovaBank' });
  await expect(block).toContainText(references[0]);
  await page.screenshot({ path: info.outputPath('bank-rendered-source.png') });

  const qr = await page.request.post('/api/vietqr', { headers, data: {
    bank: 'NovaBank', account_no: 'ACC-BOB-001', amount_vnd: 12500, add_info: 'Tea and stationery',
  } });
  expect(qr.ok()).toBe(true);
  const { payload } = await qr.json();
  await nav.getByRole('button', { name: 'QR', exact: true }).click();
  await page.getByRole('button', { name: 'Dán nội dung mã QR', exact: true }).click();
  await page.getByLabel('QR text').fill(payload);
  await page.getByRole('button', { name: 'Đọc mã QR', exact: true }).click();
  await page.getByRole('button', { name: 'Kiểm tra chuyển tiền', exact: true }).click();
  const pending = page.waitForResponse(response => response.url().endsWith('/api/transfers')
    && response.request().method() === 'POST');
  await page.getByRole('dialog', { name: 'Transfer money', exact: true })
    .getByRole('button', { name: 'Continue', exact: true }).click();
  const draft = await pending;
  expect(draft.status()).toBe(201);
  expect(await draft.json()).toMatchObject({ status: 'PENDING_OTP', source_origin: 'qr' });
  await expect(page.getByText('12,500 VND', { exact: false }).first()).toBeVisible();
  await page.screenshot({ path: info.outputPath('signed-qr-draft.png') });
});
