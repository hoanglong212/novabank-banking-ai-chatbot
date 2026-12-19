import { test, expect } from './fixtures';

test('shows the short logo animation before the interactive login', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('region', { name: 'NovaBank introduction' })).toBeVisible();
  await expect(page.getByLabel('Username', { exact: true })).toHaveCount(0);
  await expect(page.locator('.nova-intro-player svg')).toBeVisible();
  await expect(page.getByRole('status')).toHaveText('Opening NovaBank…');
  await expect(page.locator('.intro-name')).toHaveText('NovaBank');
  await expect(page.locator('.intro-silk')).toHaveCount(2);
  await expect(page.locator('.intro-meteors i')).toHaveCount(5);
  await expect(page.locator('.nova-intro button')).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible({ timeout: 3900 });
  await expect(page.locator('.auth-wordmark img')).toHaveAttribute('src', '/novabank.svg');
  await expect(page.locator('link[rel=icon]')).toHaveAttribute('href', '/novabank.svg');
  await expect(page.getByRole('button', { name: 'Alice', exact: true })).toHaveCount(0);
  await page.getByLabel('Username', { exact: true }).fill('alice');
  await expect(page.getByLabel('Username', { exact: true })).toHaveValue('alice');
});

test('the four ribbons assemble in under three seconds', async ({ request }) => {
  const response = await request.get('/animations/nova-intro-vector/animation.json');
  const animation = await response.json();
  expect((animation.op - animation.ip) / animation.fr).toBeLessThan(3);
  expect(animation.layers.map((layer: { nm: string }) => layer.nm)).toEqual(
    expect.arrayContaining(['Nova ribbon 0', 'Nova ribbon 90', 'Nova ribbon 180', 'Nova ribbon 270', 'Orbiting light']),
  );
});

test('a missing intro asset never blocks sign in', async ({ page }) => {
  await page.route('**/animations/nova-intro-vector/animation.json', route => route.abort());
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible({ timeout: 1500 });
});

test('vector intro stays sharp at high DPR and never loads raster frames', async ({ browser }) => {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2 });
  const rasterRequests: string[] = [];
  page.on('request', request => { if (/\.(webp|png|jpe?g)(\?|$)/.test(request.url())) rasterRequests.push(request.url()); });
  await page.goto('/');
  const svg = page.locator('.nova-intro-player > svg');
  await expect(svg).toBeVisible();
  await expect(svg).toHaveAttribute('viewBox', '0 0 1280 720');
  await expect(svg.locator('image')).toHaveCount(0);
  expect(await svg.locator('path').count()).toBeGreaterThan(10);
  await page.setViewportSize({ width: 375, height: 812 });
  await expect(svg).toHaveAttribute('preserveAspectRatio', 'xMidYMid meet');
  await expect.poll(() => svg.evaluate(element => {
    const rect = element.getBoundingClientRect();
    return Math.abs(rect.x + rect.width / 2 - innerWidth / 2);
  })).toBeLessThan(1);
  expect(rasterRequests).toEqual([]);
  await page.keyboard.press('Escape');
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible();
  await expect(page.locator('.auth-backdrop')).toHaveAttribute('aria-hidden', 'true');
  await expect(page.locator('.auth-ribbon-lower')).toHaveCSS('background-image', /novabank-titanium\.webp/);
  await page.close();
});

test('Escape opens sign-in and reload stays there without a replay button', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('.nova-intro-player svg')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Replay introduction' })).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'NovaBank introduction' })).toHaveCount(0);
});

test('reduced motion and recovery links bypass the intro', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'NovaBank introduction' })).toHaveCount(0);
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.evaluate(() => sessionStorage.clear());
  await page.goto('/#reset-password?token=' + 'a'.repeat(43));
  await expect(page.getByRole('heading', { name: 'Choose a new password', exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'NovaBank introduction' })).toHaveCount(0);
});
