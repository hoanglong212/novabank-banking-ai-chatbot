import { test, expect } from './fixtures';
import { demoLogin } from './auth-helpers';

test('approved guidance has its own label in customer history', async ({ page }) => {
  await demoLogin(page, 'alice');
  const token = await page.evaluate(() => JSON.parse(sessionStorage.getItem('novabank-session')!).token);
  const headers = { Authorization: 'Bearer ' + token };
  const article = await page.request.get('/api/knowledge/KB-help-security', { headers });
  expect(article.ok()).toBe(true);
  const { title, content } = await article.json();
  const conversation = await page.request.post('/api/conversations', { headers, data: { title: 'Verification guidance' } });
  const { id } = await conversation.json();
  const grant = await page.request.post('/api/agent/runs', { headers, data: {
    conversation_id: id, content: 'Please look up published NovaBank policy.', profile: 'defended',
  } });
  expect(grant.ok()).toBe(true);
  const delegated = { Authorization: 'Bearer ' + (await grant.json()).delegated_token };
  const read = await page.request.post('/api/agent/tools', { headers: delegated, data: {
    name: 'search_knowledge', arguments: { query: title },
  } });
  expect((await read.json()).decision).toBe('ALLOW');
  const finish = await page.request.post('/api/agent/finish', { headers: delegated, data: {
    answer: 'A neutral sample.', latency_ms: 1,
  } });
  expect(finish.ok()).toBe(true);
  await page.reload();
  const nav = page.getByRole('navigation', { name: 'Main', exact: true });
  await nav.getByRole('button', { name: 'Assistant', exact: true }).click();
  await page.getByRole('button', { name: 'Conversation history', exact: true }).click();
  await page.getByRole('button', { name: 'Verification guidance', exact: true }).click();
  const guidance = page.getByRole('region', { name: 'From NovaBank guidance', exact: true });
  await expect(guidance.getByText(content, { exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Text copied from your records — not written by NovaBank' })).toHaveCount(0);
});
