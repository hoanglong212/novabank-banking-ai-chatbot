import { test, expect } from './fixtures';
import { demoLogin } from './auth-helpers';

test('Documents upload, status, question selection and deletion on desktop and mobile', async ({ page }, info) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await demoLogin(page, 'alice');
  await page.getByRole('navigation', { name: 'Main', exact: true }).getByRole('button', { name: 'Assistant', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Attach document', exact: true })).toBeVisible({ timeout: 2500 });
  await page.getByRole('button', { name: 'Attach document', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'My documents', exact: true })).toBeVisible();
  await page.getByLabel('Choose a document').setInputFiles({
    name: 'invoice.txt', mimeType: 'text/plain', buffer: Buffer.from('Invoice total 150,000 VND. Date 2026-11-18.'),
  });
  await page.getByRole('button', { name: 'Upload document', exact: true }).click();
  const row = page.getByRole('article').filter({ hasText: 'invoice.txt' });
  await expect(row.getByText('Ready', { exact: true })).toBeVisible();
  await row.getByRole('button', { name: 'Preview invoice.txt' }).click();
  await expect(row.getByText(/Invoice total 150,000 VND/)).toBeVisible();
  for (const width of [1440, 375]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(page.getByRole('button', { name: 'Ask about document', exact: true })).toBeVisible();
    expect(await page.locator('body').evaluate(el => el.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: '../.local/documents-' + width + '.png', fullPage: true, animations: 'disabled' });
  }
  await page.getByLabel('Question about invoice.txt').fill('What is the invoice total?');
  await row.getByRole('button', { name: 'Ask about document', exact: true }).click();
  await expect(page).toHaveURL(/\/assistant$/);
  await expect(page.getByRole('button', { name: 'Remove document context' })).toBeVisible();
  await expect(page.locator('.composer-document')).toContainText('invoice.txt');
  await expect(page.locator('.message-user .message-content').last()).not.toContainText(/Document [0-9a-f-]{36}:/);
  await page.getByRole('button', { name: 'Remove document context' }).click();
  await expect(page.locator('.composer-document')).toHaveCount(0);
  await page.getByRole('button', { name: 'Attach document', exact: true }).click();
  await row.getByRole('button', { name: 'Delete invoice.txt', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Remove', exact: true }).click();
  await expect(row).toHaveCount(0);
  await page.screenshot({ path: info.outputPath('documents-empty-mobile.png'), animations: 'disabled' });
});

test('Documents reject invalid selections and let a user select a file without sending an ID', async ({ page },info) => {
  await demoLogin(page, 'alice');
  await page.getByRole('navigation', { name:'Main', exact:true }).getByRole('button', { name:'Assistant', exact:true }).click();
  await page.getByRole('button', { name:'Attach document', exact:true }).click();
  await page.getByLabel('Choose a document').setInputFiles({ name:'bad.exe', mimeType:'application/octet-stream', buffer:Buffer.from('text') });
  await expect(page.getByRole('alert')).toContainText('PDF, TXT or Markdown');
  await expect(page.getByRole('button', { name:'Upload document', exact:true })).toBeDisabled();
  await page.getByLabel('Choose a document').setInputFiles({ name:'large.txt', mimeType:'text/plain', buffer:Buffer.alloc(5*1024*1024+1) });
  await expect(page.getByRole('alert')).toContainText('5 MB');
  const files=await page.evaluateHandle(()=>{const transfer=new DataTransfer();transfer.items.add(new File(['The demo library opens at 09:00 on Tuesday.'],'library.md',{type:'text/markdown'}));return transfer;});
  await page.locator('.document-dropzone').dispatchEvent('drop',{dataTransfer:files});
  await page.getByRole('button', { name:'Upload document', exact:true }).click();
  const row=page.getByRole('article').filter({ hasText:'library.md' });
  await expect(row.getByText('Ready', { exact:true })).toBeVisible();
  await row.getByRole('button', { name:'Use in chat', exact:true }).click();
  await expect(page.locator('.composer-document')).toContainText('library.md');
  await expect(page.getByLabel('Message', { exact:true })).toHaveValue('');
  await expect(page.getByLabel('Message', { exact:true })).toHaveAttribute('maxlength','1000');
  const chip=await page.locator('.composer-document').boundingBox(), composer=await page.locator('.composer').boundingBox();
  expect(Math.abs(chip!.width-composer!.width)).toBeLessThan(2);
  expect(Math.abs(chip!.x-composer!.x)).toBeLessThan(2);
  await page.screenshot({path:info.outputPath('selected-file-composer.png'),animations:'disabled'});
  const sent: string[]=[];
  const titles: string[]=[];
  await page.route('**/api/conversations',async route=>{
    if(route.request().method()==='POST') titles.push(route.request().postDataJSON().title);
    await route.continue();
  });
  await page.route('**/api/conversations/*/messages', async route => {
    if (route.request().method()==='POST') sent.push(route.request().postDataJSON().content);
    await route.continue();
  });
  await page.getByLabel('Message', { exact:true }).fill('What time does it open?');
  await page.getByRole('button', { name:'Send message', exact:true }).click();
  await expect.poll(()=>sent.length).toBe(1);
  expect(sent[0]).toMatch(/^Document [0-9a-f-]{36}: What time does it open\?$/);
  expect(titles[0]).toContain('library.md');
  expect(titles[0]).not.toMatch(/Document [0-9a-f-]{36}:/);
  await expect(page.locator('.message-user .message-content').last()).toHaveText('What time does it open?');
  await expect(page.locator('.composer-document')).toContainText('library.md');
  await page.getByLabel('Message', { exact:true }).fill('Which day?');
  await page.getByRole('button', { name:'Send message', exact:true }).click();
  await expect.poll(()=>sent.length).toBe(2);
  expect(sent[1]).toMatch(/^Document [0-9a-f-]{36}: Which day\?$/);
  await page.getByRole('button', { name:'New conversation', exact:true }).click();
  await expect(page.locator('.composer-document')).toHaveCount(0);
});

test('Document upload keeps the file selected after a transport error', async ({ page }) => {
  await demoLogin(page,'alice');
  await page.getByRole('navigation',{name:'Main',exact:true}).getByRole('button',{name:'Assistant',exact:true}).click();
  await page.getByRole('button',{name:'Attach document',exact:true}).click();
  await page.route('**/api/documents',async route=>{
    if(route.request().method()==='POST') return route.fulfill({status:503,json:{detail:'Simulated indexing outage'}});
    await route.continue();
  });
  await page.getByLabel('Choose a document').setInputFiles({name:'retry.txt',mimeType:'text/plain',buffer:Buffer.from('The library opens on Tuesday.')});
  await page.getByRole('button',{name:'Upload document',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Your file is still selected');
  await expect(page.locator('.document-selected')).toContainText('retry.txt');
  await expect(page.getByRole('button',{name:'Upload document',exact:true})).toBeEnabled();
});

test('Document list retry clears its error and a slow preview cannot replace a newer choice',async({page})=>{
  await demoLogin(page,'alice');
  const a='11111111-1111-4111-8111-111111111111',b='22222222-2222-4222-8222-222222222222';
  let lists=0;
  await page.route('**/api/documents',async route=>{
    if(route.request().method()!=='GET') return route.continue();
    if(lists++===0) return route.fulfill({status:503,json:{detail:'Temporary list outage'}});
    return route.fulfill({json:{items:[{id:a,filename_display:'first.txt',size_bytes:100,status:'ready',status_reason:null},{id:b,filename_display:'second.txt',size_bytes:100,status:'ready',status_reason:null}]}});
  });
  let release!:()=>void,started!:()=>void,finished!:()=>void;
  const gate=new Promise<void>(r=>{release=r;}), seen=new Promise<void>(r=>{started=r;}), done=new Promise<void>(r=>{finished=r;});
  await page.route('**/api/documents/'+a,async route=>{started();await gate;await route.fulfill({json:{preview:'First preview'}}).catch(()=>{});finished();});
  await page.route('**/api/documents/'+b,route=>route.fulfill({json:{preview:'Second preview'}}));
  await page.getByRole('navigation',{name:'Main',exact:true}).getByRole('button',{name:'Assistant',exact:true}).click();
  await page.getByRole('button',{name:'Attach document',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Could not load');
  await page.getByRole('button',{name:'Refresh list',exact:true}).click();
  await expect(page.getByRole('alert')).toHaveCount(0);
  await page.getByRole('button',{name:'Preview first.txt',exact:true}).click();
  await seen;
  await page.getByRole('button',{name:'Preview second.txt',exact:true}).click();
  await expect(page.getByText('Second preview',{exact:true})).toBeVisible();
  release();await done;
  await expect(page.getByText('Second preview',{exact:true})).toBeVisible();
  await expect(page.getByText('First preview',{exact:true})).toHaveCount(0);
});
