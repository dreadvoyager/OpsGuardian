import { readFileSync } from 'node:fs';
import { setTimeout as delay } from 'node:timers/promises';
import { expect, test } from '@playwright/test';

const baseURL = `http://127.0.0.1:${Number(process.env.OPSGUARDIAN_DASHBOARD_PORT || 8080)}`;
const checkout = `http://127.0.0.1:${Number(process.env.OPSGUARDIAN_CHECKOUT_PORT || 8002)}/checkout`;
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
  await page.getByRole('group', { name: 'Incident type' }).getByRole('button', { name: 'Errors' }).click();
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
  const status = await page.request.get('/api/v1/incidents?rule_id=high_5xx');
  expect(status.ok()).toBeTruthy();
  expect((await status.json()).items).toHaveLength(1);
});

test('dashboard interactions expose loading, filtering, and timeline details', async ({ page }) => {
  let releaseList;
  let listGate = new Promise((resolve) => { releaseList = resolve; });
  await page.route(/\/api\/v1\/incidents(?:\?.*)?$/, async (route) => {
    await listGate;
    await route.continue();
  });
  await page.goto('/dashboard/');
  await expect(page.getByText('Loading incidents…', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Refreshing…' })).toBeDisabled();
  releaseList();

  const incident = page.getByRole('button', { name: /High checkout error rate/ });
  await expect(incident).toBeVisible();
  const type = page.getByRole('group', { name: 'Incident type' });
  await type.getByRole('button', { name: 'Errors' }).click();
  await expect(incident).toBeVisible();
  const filter = page.getByRole('searchbox', { name: 'Filter incidents or find an exact ID' });
  await filter.fill('missing synthetic value');
  await expect(incident).toHaveCount(0);
  await expect(page.getByText('No incidents match this filter.')).toBeVisible();
  await page.getByRole('button', { name: 'Clear filter' }).click();
  await expect(incident).toBeVisible();

  let releaseTimeline;
  const timelineGate = new Promise((resolve) => { releaseTimeline = resolve; });
  await page.route(/\/api\/v1\/incidents\/[^/]+\/timeline\?/, async (route) => {
    await timelineGate;
    await route.continue();
  });
  await incident.click();
  await expect(page.getByText('Loading timeline…', { exact: true })).toBeVisible();
  releaseTimeline();
  await page.getByText('Checkout high 5xx alert received').first().click();
  await expect(page.getByText('incident.detected', { exact: true })).toBeVisible();
  await page.getByText('Checkout high 5xx alert received').first().click();
  await expect(page.getByText('incident.detected', { exact: true })).toBeHidden();

  await expect(page.getByRole('button', { name: 'Refresh', exact: true })).toBeEnabled();
  listGate = new Promise((resolve) => { releaseList = resolve; });
  await page.getByRole('button', { name: 'Refresh', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Refreshing…' })).toBeDisabled();
  await expect(incident).toBeVisible();
  releaseList();
  await expect(page.getByRole('button', { name: 'Refresh', exact: true })).toBeEnabled();
});

test('dashboard menu filters persisted incident types', async ({ page }) => {
  test.skip(process.env.OPSGUARDIAN_ALL_TYPES !== '1', 'requires all three sandbox incidents');
  await page.goto('/dashboard/');
  const menu = page.getByRole('group', { name: 'Incident type' });
  const list = page.getByRole('region', { name: 'Incident list' });
  const types = [
    ['Errors', 'High checkout error rate'],
    ['Latency', 'High checkout latency'],
    ['Telemetry', 'Checkout telemetry unavailable'],
  ];
  for (const [filter, title] of types) {
    const button = menu.getByRole('button', { name: filter, exact: true });
    await button.click();
    await expect(button).toHaveAttribute('aria-pressed', 'true');
    await expect(list.getByRole('listitem')).toHaveCount(1);
    await expect(list.getByRole('button', { name: new RegExp(title) })).toBeVisible();
  }
  await menu.getByRole('button', { name: 'All types' }).click();
  await expect(list.getByRole('listitem')).toHaveCount(3);
});

test('workspace navigation adapts to mobile and respects reduced motion', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/dashboard/');

  const navigation = page.getByRole('navigation', { name: 'Dashboard tools', includeHidden: true });
  await expect(navigation).toBeHidden();
  const toggle = page.getByRole('button', { name: 'Open navigation' });
  await toggle.focus();
  await toggle.press('Enter');
  await expect(toggle.or(page.getByRole('button', { name: 'Close navigation' })))
    .toHaveAttribute('aria-expanded', 'true');
  await expect(navigation.getByRole('link', { name: 'Prometheus alerts' })).toBeVisible();
  await page.getByRole('button', { name: 'Close navigation' }).click();
  await expect(navigation).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const hero = page.getByRole('heading', { name: 'Incidents', exact: true });
  expect(await hero.evaluate((node) => getComputedStyle(node.closest('header')).animationName))
    .toBe('none');

  await page.setViewportSize({ width: 1200, height: 820 });
  await expect(navigation.getByRole('link', { name: 'Scrape targets' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Open navigation' })).toBeHidden();
});

test('live incident notifications highlight the matching row briefly', async ({ page }) => {
  await page.addInitScript(() => {
    window.EventSource = class extends window.EventSource {
      constructor(...args) {
        super(...args);
        window.testIncidentStream = this;
      }
    };
  });
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/dashboard/');
  await expect(page.getByRole('status').filter({ hasText: 'Live updates' })).toBeVisible();
  const row = page.getByRole('button', { name: /High checkout error rate/ });
  await expect(row).toBeVisible();
  const response = await page.request.get('/api/v1/incidents?rule_id=high_5xx&lifecycle=open');
  expect(response.ok()).toBeTruthy();
  const id = (await response.json()).items[0].id;
  await page.evaluate((incidentId) => {
    window.testIncidentStream.dispatchEvent(new MessageEvent('incident', {
      data: JSON.stringify({ incident_id: incidentId }),
    }));
  }, id);
  await expect(row).toHaveAttribute('data-updated', 'true');
  expect(await row.evaluate((node) => getComputedStyle(node).animationName)).toBe('incident-update');
  await expect(row).toHaveAttribute('data-updated', 'false');
});

test('incident investigation shows sourced evidence and explains why patching is gated', async ({ page }) => {
  await page.goto('/dashboard/');
  await page.getByRole('button', { name: /High checkout error rate/ }).click();
  const response = page.waitForResponse((result) =>
    new URL(result.url()).pathname.endsWith('/investigation') && result.ok()
  );
  await page.locator('summary').getByText('Investigation', { exact: true }).click();
  const investigation = await (await response).json();
  const detail = page.getByRole('region', { name: 'Incident details' });
  const panel = detail.locator('details').filter({ has: page.getByText('Investigation', { exact: true }) });
  await expect(panel.getByText('Needs investigation · Rule-based')).toBeVisible();
  await expect(panel.getByText(/^alertmanager$/i)).toBeVisible();
  await expect(panel.getByText('Verified deployment revision', { exact: true })).toBeVisible();
  if (process.env.OPSGUARDIAN_EXPECT_LOG_EVIDENCE === '1') {
    expect(investigation.storage).toBe('saved');
    expect(investigation.bundle.missing).not.toContain('correlated_logs');
    await expect(panel.getByText(/^loki$/i)).toBeVisible();
    await expect(panel.getByText('Checkout logged a TypeError during the incident window.')).toBeVisible();
  }
  expect(investigation.diagnosis.patch_eligible).toBe(false);
});

test('an incident reference is displayed, searchable, and opens its saved evidence', async ({ page }) => {
  await page.goto('/dashboard/');
  const list = page.getByRole('region', { name: 'Incident list' });
  const row = list.getByRole('button', { name: /High checkout error rate/ });
  const reference = (await row.getByText(/^INC\d{3,19}$/).textContent()).trim();
  const filter = page.getByRole('searchbox', { name: 'Filter incidents or find an exact ID' });
  const searched = page.waitForResponse((response) =>
    new URL(response.url()).searchParams.get('reference') === reference && response.ok()
  );
  await filter.fill(reference.toLowerCase());
  await searched;
  await expect(list.getByRole('listitem')).toHaveCount(1);
  await row.click();
  const detail = page.getByRole('region', { name: 'Incident details' });
  await expect(detail.getByText(reference, { exact: true })).toBeVisible();
  const investigation = page.waitForResponse((response) =>
    new URL(response.url()).pathname.endsWith('/investigation') && response.ok()
  );
  await detail.locator('summary').getByText('Investigation', { exact: true }).click();
  await expect(detail.getByText(/Saved evidence/)).toBeVisible();
  const snapshot = await (await investigation).json();
  expect(snapshot.bundle.incident_reference).toBe(reference);
  expect(snapshot.captured_bundle_sha256).toMatch(/^[a-f0-9]{64}$/);
});

test('sandbox approver authorizes the exact recovery image', async ({ page }) => {
  test.skip(process.env.OPSGUARDIAN_APPROVAL_DEMO !== '1', 'requires a pending recovery proposal');
  await page.goto('/dashboard/');
  await page.getByRole('button', { name: /High checkout error rate/ }).click();
  const panel = page.getByRole('region', { name: 'Sandbox recovery' });
  await expect(panel.getByText('Awaiting approval')).toBeVisible();
  await expect(panel.getByText(/^sha256:[a-f0-9]{64}$/)).toBeVisible();
  const token = panel.getByLabel('Sandbox approver token');
  await token.fill('viewer cannot approve a manual recovery');
  await panel.getByRole('button', { name: 'Approve this image' }).click();
  await expect(panel.getByRole('alert')).toHaveText('This recovery action requires a different role');
  await token.fill(readFileSync(new URL('../../../.local/recovery-approver-token', import.meta.url), 'utf8').trim());
  await panel.getByRole('button', { name: 'Approve this image' }).click();
  await expect(panel.getByText('Approved for local rollout')).toBeVisible();
  await expect(page.getByText('Sandbox approver authorized the exact recovery image')).toBeVisible();
});

test('verified manual recovery renders the resolved incident and audit timeline', async ({ page }) => {
  test.skip(process.env.OPSGUARDIAN_VERIFY_DEMO !== '1', 'requires a completed recovery');
  await page.goto('/dashboard/');
  await page.getByRole('button', { name: 'Closed incidents', exact: true }).click();
  await page.getByRole('button', { name: /High checkout error rate.*RESOLVED/ }).click();
  const panel = page.getByRole('region', { name: 'Sandbox recovery' });
  await expect(panel.getByText('Recovery verified', { exact: true })).toBeVisible();
  const detail = page.getByRole('region', { name: 'Incident details' });
  await expect(detail.getByText('RESOLVED', { exact: true })).toBeVisible();
  await expect(detail.getByText('Recovery verified against the approved image and fresh checkout telemetry')).toBeVisible();
  const progress = detail.getByRole('region', { name: 'Incident progress' });
  await expect(progress.getByText('Recovery verified', { exact: true })).toBeVisible();
  await expect(progress.getByText('Image rollout observed', { exact: true })).toBeVisible();
  const reference = await detail.getByLabel('Incident reference').textContent();
  const download = page.waitForEvent('download');
  await detail.getByRole('link', { name: 'Download audit JSON' }).click();
  expect((await download).suggestedFilename()).toBe(`${reference.trim()}-audit.json`);
});

test('open and closed queues share reference search and display the audit actor', async ({ page }) => {
  test.skip(process.env.OPSGUARDIAN_HISTORY_DEMO !== '1', 'requires labeled closed history examples');
  await page.goto('/dashboard/');
  const list = page.getByRole('region', { name: 'Incident list' });
  const open = page.getByRole('button', { name: 'Open incidents', exact: true });
  const closed = page.getByRole('button', { name: 'Closed incidents', exact: true });
  await expect(open).toHaveAttribute('aria-pressed', 'true');
  await expect(list.getByRole('button', { name: /DETECTED/ }).first()).toBeVisible();
  await expect(list.getByRole('button', { name: /ARCHIVED|RESOLVED/ })).toHaveCount(0);
  await closed.click();
  await expect(closed).toHaveAttribute('aria-pressed', 'true');
  const example = list.getByRole('button', { name: /ARCHIVED.*Demo example/ }).first();
  await expect(example).toBeVisible();
  await expect(list.getByRole('button', { name: /DETECTED/ })).toHaveCount(0);
  const reference = (await example.getByText(/^INC\d{3,19}$/).textContent()).trim();
  await open.click();
  await list.getByRole('searchbox').fill(reference.toLowerCase());
  await expect(list.getByRole('listitem')).toHaveCount(1);
  await example.click();
  const detail = page.getByRole('region', { name: 'Incident details' });
  await expect(detail.getByRole('heading', { name: 'Audit timeline' })).toBeVisible();
  const archiveEvent = page.getByText('Synthetic example archived for the demo', { exact: true });
  const entry = detail.getByRole('listitem').filter({ has: archiveEvent });
  await archiveEvent.click();
  await expect(entry.getByText('sandbox-fixture (service)', { exact: true })).toBeVisible();
  await expect(entry.getByText('fixture', { exact: true })).toBeVisible();
  await expect(entry.getByText('Correlation ID', { exact: true })).toBeVisible();
});

test('incident progress refreshes in place when a recovery event arrives', async ({ page }) => {
  await page.addInitScript(() => {
    window.EventSource = class extends window.EventSource {
      constructor(...args) {
        super(...args);
        window.testIncidentStream = this;
      }
    };
  });
  const incidents = await page.request.get('/api/v1/incidents?rule_id=high_5xx&lifecycle=open');
  const incident = (await incidents.json()).items[0];
  const incidentPath = `/api/v1/incidents/${incident.id}`;
  let status = 'proposed';
  const properties = () => ({ recovery_status: status, state_version: status === 'proposed' ? 10 : 11 });
  await page.route(/\/api\/v1\/incidents\?/, async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.items = data.items.map((item) => item.id === incident.id ? { ...item, ...properties() } : item);
    await route.fulfill({ response, json: data });
  });
  await page.route(`**${incidentPath}`, (route) => route.fulfill({ json: { ...incident, ...properties() } }));
  await page.route(`**${incidentPath}/recovery`, (route) => route.fulfill({ json: {
    enabled: true,
    approved_at: status === 'deploying' ? incident.opened_at : null,
    recovery: {
      status, image_id: `sha256:${'a'.repeat(64)}`,
      started_at: status === 'deploying' ? incident.opened_at : null,
      expires_at: null, observed_at: null, completed_at: null,
    },
  } }));
  await page.goto('/dashboard/');
  await expect(page.getByRole('status').filter({ hasText: 'Live updates' })).toBeVisible();
  const row = page.getByRole('button', { name: /High checkout error rate/ });
  await row.click();
  const progress = page.getByRole('region', { name: 'Incident progress' });
  await expect(progress.getByText('Awaiting approval', { exact: true })).toBeVisible();
  status = 'deploying';
  await page.evaluate((id) => {
    window.testIncidentStream.dispatchEvent(new MessageEvent('incident', { data: JSON.stringify({ incident_id: id }) }));
  }, incident.id);
  await expect(progress.getByText('Applying approved image', { exact: true })).toBeVisible();
  await expect(row).toContainText('Applying approved image');
});

test('project checks display recorded backend verification and test names', async ({ page }) => {
  test.skip(process.env.OPSGUARDIAN_LIVE_CHECKS !== '1', 'requires a local test-live report');
  await page.goto('/dashboard/#project-checks');
  const panel = page.locator('#project-checks');
  await expect(panel.getByText('Python tests and coverage')).toBeVisible();
  await expect(panel.getByRole('status')).toContainText(/\d+ passed/);
  await panel.getByText('Individual backend tests', { exact: true }).click();
  await panel.getByText(/^alerts \(\d+\)$/i).click();
  await expect(panel.getByText('valid alert is allowlisted and acknowledged')).toBeVisible();
});
