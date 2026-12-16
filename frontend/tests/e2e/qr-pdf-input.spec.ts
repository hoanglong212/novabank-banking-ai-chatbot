import { test, expect } from './fixtures';
import { demoLogin } from './auth-helpers';

test('VietQR shows quoted text with no payment action', async ({ page }) => {
  await demoLogin(page, 'alice');
  const nav = page.getByRole('navigation', { name: 'Main', exact: true });
  await nav.getByRole('button', { name: 'QR', exact: true }).click();
  await page.getByRole('button', { name: 'Dán nội dung mã QR' }).click();
  await page.getByLabel('QR text').fill(
    '00020101021238550010A000000727012500069709990111001234567890208QRIBFTTA53037045405500005802VN5914<b>Example</b>62150811Invoice 123630456A5',
  );
  await page.getByRole('button', { name: 'Đọc mã QR' }).click();
  const display = page.getByRole('dialog', { name: 'Real VietQR code: the simulated bank cannot pay it' });
  await expect(display.locator('q')).toHaveText(['970999', '00123456789', '50000', 'Invoice 123', '<b>Example</b>']);
  await expect(display.locator('q b')).toHaveCount(0);
  await expect(display.getByRole('button')).toHaveCount(1); // Close
});

test('chat shows the PDF attachment while sending only the typed message', async ({ page }) => {
  await demoLogin(page, 'alice');
  const nav = page.getByRole('navigation', { name: 'Main', exact: true });
  await nav.getByRole('button', { name: 'Assistant', exact: true }).click();
  await page.getByLabel('Choose attachment', { exact: true }).setInputFiles({
    name: 'receipt.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\nSynthetic receipt contents'),
  });
  await expect(page.getByRole('button', { name: 'Remove attachment' })).toBeVisible();
  const content = 'What is my balance?';
  await page.getByRole('textbox', { name: 'Message', exact: true }).fill(content);
  const sent = page.waitForRequest(request => request.method() === 'POST' &&
    /\/api\/conversations\/[^/]+\/(messages|stream)$/.test(new URL(request.url()).pathname));
  await page.getByRole('button', { name: 'Send message', exact: true }).click();
  expect(Object.values((await sent).postDataJSON())).toContain(content);
  expect((await sent).postData()).not.toMatch(/receipt|attachment|application\/pdf/i);
  await expect(page.getByRole('button', { name: 'Send message', exact: true })).toBeVisible();
  await expect(page.getByRole('log', { name: 'Conversation messages' }).getByText('receipt.pdf', { exact: true })).toBeVisible();
});
