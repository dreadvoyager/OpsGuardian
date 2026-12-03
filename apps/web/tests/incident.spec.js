import { readFileSync } from 'node:fs';
import { setTimeout as delay } from 'node:timers/promises';
import { expect, test } from '@playwright/test';

const baseURL = 'http://127.0.0.1:8080';
const checkout = 'http://127.0.0.1:8002/checkout';
const fixture = { sku: 'demo-widget', unit_price_cents: 1000, quantity: 2 };

test.use({
  baseURL,
  channel: process.env.OPSGUARDIAN_BROWSER_CHANNEL || 'chromium',
  httpCredentials: {
    username: 'viewer',
    password: readFileSync(new URL('../../../.local/dashboard-token', import.meta.url), 'utf8').trim(),
    origin: baseURL,
  },
});

test('a real checkout fault reaches the open incident dashboard and timeline', async ({ page, request }) => {
  test.setTimeout(65_000);
  await page.goto('/dashboard/');
  await expect(page.getByRole('heading', { name: 'Incidents', exact: true })).toBeVisible();
  await expect(page.getByText('No incidents recorded on this page.')).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'Live updates' })).toBeVisible();
  expect((await request.post(checkout, { data: fixture })).status()).toBe(500);
  await delay(2500); // Establish a Prometheus sample before sustained traffic.

  const started = Date.now();
  const load = async () => {
    for (let index = 0; index < 100; index += 1) {
      expect((await request.post(checkout, { data: fixture })).status()).toBe(500);
      await delay(200);
    }
  };
  const observe = async () => {
    const row = page.getByRole('button', { name: /High checkout error rate/ });
    await expect(row).toBeVisible({ timeout: 30_000 });
    console.info(`Fault visible in browser after ${Date.now() - started} ms`);
    await row.click();
    await expect(page.getByText('Checkout high 5xx alert received')).toBeVisible();
    await expect(page.getByRole('region', { name: 'Incident details' })).toContainText('DETECTED');
    await expect(row).toHaveCount(1);
  };
  await Promise.all([load(), observe()]);
  const status = await page.request.get('/api/v1/incidents');
  expect(status.ok()).toBeTruthy();
  expect((await status.json()).items).toHaveLength(1);
});
