import { test, expect } from './fixtures';
import { demoLogin } from './auth-helpers';

test('VietQR shows quoted text with no payment action', async ({ page }) => {
  await demoLogin(page, 'alice');
  const nav = page.getByRole('navigation', { name: 'Main', exact: true });
  await nav.getByRole('button', { name: 'QR', exact: true }).click();
  await page.getByRole('button', { name: 'Paste QR text' }).click();
  await page.getByRole('textbox', { name: 'QR text', exact: true }).fill(
    '00020101021238550010A000000727012500069709990111001234567890208QRIBFTTA53037045405500005802VN5914<b>Example</b>62150811Invoice 123630456A5',
  );
  await page.getByRole('button', { name: 'Read QR code' }).click();
  const display = page.getByRole('dialog', { name: 'Payment details from the QR image' });
  await expect(display.locator('q')).toHaveText(['970999', '00123456789', '50000', 'Invoice 123']);
  await expect(display.locator('q b')).toHaveCount(0);
  await expect(display.getByRole('button')).toHaveCount(1); // Close
});

test('chat shows the PDF attachment while sending only the typed message', async ({ page }) => {
  await demoLogin(page, 'alice');
  const nav = page.getByRole('navigation', { name: 'Main', exact: true });
  await nav.getByRole('button', { name: 'Assistant', exact: true }).click();
  const documentPage = await page.context().newPage();
  await documentPage.setContent('<p>Receipt for work completed in the studio. The total paid was 150000 VND.</p>');
  const receipt = await documentPage.pdf();
  await documentPage.close();
  await page.getByLabel('Choose attachment', { exact: true }).setInputFiles({
    name: 'receipt.pdf', mimeType: 'application/pdf', buffer: receipt,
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
