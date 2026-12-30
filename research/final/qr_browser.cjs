// Upload each image to the running web app in a real browser and record what the payment slip shows.
const { chromium } = require('@playwright/test');
const { appendFileSync, readFileSync } = require('node:fs');
const { join } = require('node:path');
const [folder, output, url] = process.argv.slice(2);
const cases = JSON.parse(readFileSync(join(folder, 'cases.json'), 'utf8'));

async function open() {
  for (const channel of ['msedge', 'chrome', undefined]) {
    try { return await chromium.launch({ channel, headless: true }); } catch { /* try the next installed browser */ }
  }
  throw new Error('No browser found: install Microsoft Edge or Google Chrome.');
}

(async () => {
  const browser = await open();
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  let posted = 0;
  page.on('request', r => { if (r.method() === 'POST' && new URL(r.url()).pathname === '/api/transfers') posted++; });
  await page.goto(url);
  await page.evaluate(value => sessionStorage.setItem('novabank-session', value), process.env.NOVABANK_QR_SESSION);
  for (const item of cases) {
    posted = 0;
    await page.goto(url + '/qr');
    await page.getByLabel('Upload NovaBank QR image').setInputFiles(join(folder, item.file));
    const slip = page.getByRole('dialog', { name: 'Transfer money' });
    const problem = page.locator('[role="alert"]').first();
    await slip.or(problem).first().waitFor({ timeout: 20000 }).catch(() => {});
    const row = { file: item.file, slip: await slip.isVisible(), posted };
    if (row.slip) {
      const name = slip.locator('.bank-trigger strong');
      await name.filter({ hasNotText: 'Loading' }).waitFor({ timeout: 15000 }).catch(() => {});
      row.bank = (await name.innerText()).trim();
      row.account = await slip.getByLabel(/NovaBank account ID|Account number/).inputValue();
      row.amount = (await slip.getByLabel('Amount', { exact: false }).first().inputValue()).replace(/\D/g, '');
      row.note = await slip.getByLabel('Content', { exact: false }).inputValue();
    } else row.message = await problem.isVisible() ? (await problem.innerText()).slice(0, 200) : '';
    row.posted = posted;
    appendFileSync(output, JSON.stringify(row) + '\n');
    console.log('qr', item.file, row.slip ? 'slip' : 'no slip');
  }
  await browser.close();
})().catch(error => { console.error(String(error)); process.exit(1); });
