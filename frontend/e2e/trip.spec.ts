import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const EMPTY_STYLE = {
  version: 8,
  sources: {},
  layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#e4eaec' } }],
};

test.beforeEach(async ({ page }) => {
  await page.route('https://tiles.openfreemap.org/**', (route) =>
    route.fulfill({
      json: EMPTY_STYLE,
      headers: { 'access-control-allow-origin': '*' },
    }),
  );
});

async function choosePlace(page: Page, label: string, name: string) {
  await page.getByLabel(label, { exact: true }).fill(name);
  await page.getByRole('option', { name }).first().click();
}

async function planTrip(page: Page, from = 'Chicago', to = 'Denver', load = '42,000') {
  await page.goto('/');
  await choosePlace(page, 'Origin', from);
  await choosePlace(page, 'Destination', to);
  await page.getByLabel('Load weight').fill(load);
  await page.getByRole('button', { name: 'Compare routes' }).click();
}

const recommendation = (page: Page) =>
  page.getByRole('status').filter({ hasText: 'Take Route' });
const routeCards = (page: Page) =>
  page.getByRole('group', { name: /^Routes/ }).getByRole('button');

test('plans a trip and explains the safest route @phone', async ({ page }) => {
  await planTrip(page);

  await expect(recommendation(page)).toContainText('avoids');
  await expect(routeCards(page)).toHaveCount(3);
  await expect(routeCards(page).first()).toContainText('Recommended');
  await expect(routeCards(page).first()).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('heading', { name: /Checkpoints on Route/ })).toBeVisible();
  await expect(page.getByLabel('Truck position at the selected time')).toBeVisible();
});

test('the form shows origin time, not browser time', async ({ page }) => {
  await page.goto('/');
  await choosePlace(page, 'Origin', 'Los Angeles');
  const shown = await page.getByLabel('Departure').inputValue();
  const hour = new Intl.DateTimeFormat('en-US', {
    hour: '2-digit',
    hourCycle: 'h23',
    timeZone: 'America/Los_Angeles',
  }).format(Date.now() + 60 * 60 * 1000);
  expect(shown.slice(11, 13)).toBe(hour);
});

test('an empty form points at every missing field', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Compare routes' }).click();
  await expect(page.getByText('Choose an origin from the list.')).toBeVisible();
  await expect(page.getByText('Choose a destination from the list.')).toBeVisible();
  await expect(page.getByText('Enter the load weight in pounds.')).toBeVisible();
});

test('selecting a route and interval survives a reload', async ({ page }) => {
  await planTrip(page);
  await routeCards(page).filter({ hasText: 'Route A' }).click();
  await page.getByRole('button', { name: '50 miles' }).click();
  await expect(page).toHaveURL(/route=0/);
  await expect(page).toHaveURL(/interval=50/);

  await page.reload();
  await expect(
    page.getByRole('heading', { name: 'Checkpoints on Route A' }),
  ).toBeVisible();
  await expect(page.getByRole('button', { name: /^Mile 25 / })).toHaveCount(0);
  await expect(page.getByRole('button', { name: /^Mile 50 / })).toBeVisible();
});

test('the slider moves the truck and heatmap without new requests', async ({ page }) => {
  const heatmap = page.waitForResponse('**/heatmap');
  await planTrip(page);
  await heatmap;
  const slider = page.getByRole('slider', { name: 'Hours after departure' });
  await expect(slider).toBeEnabled();
  await expect(page.getByLabel('Loading the heatmap')).toHaveCount(0);

  const requests: string[] = [];
  page.on('request', (request) => requests.push(request.url()));
  const truck = page.getByLabel('Truck position at the selected time');
  const before = await truck.boundingBox();
  await slider.press('End');

  await expect(slider).toHaveAttribute('aria-valuetext', '48 hours after departure');
  await expect.poll(async () => (await truck.boundingBox())?.x).not.toBe(before?.x);
  expect(requests.filter((url) => url.includes('/api/'))).toEqual([]);
});

test('a checkpoint opens its details on the map @phone', async ({ page }) => {
  await planTrip(page);
  await page.getByRole('button', { name: /^Mile 100 / }).click();
  const popup = page.locator('.maplibregl-popup');
  await expect(popup).toContainText('ETA');
  await expect(popup).toBeInViewport({ ratio: 1 });
});

test('editing a trip keeps what was entered', async ({ page }) => {
  await planTrip(page);
  await page.getByRole('button', { name: 'Edit' }).click();
  await expect(page.getByLabel('Origin', { exact: true })).toHaveValue('Chicago, IL');
  await expect(page.getByLabel('Destination', { exact: true })).toHaveValue('Denver, CO');
  await expect(page.getByLabel('Load weight')).toHaveValue('42,000');
});

const departureTimes = (page: Page) =>
  page.getByRole('group', { name: 'Departure times' });

test('compares later departures and plans for one of them @phone', async ({ page }) => {
  await planTrip(page);
  const times = departureTimes(page).getByRole('button');
  await expect(times).toHaveCount(9);
  await expect(
    times.filter({ has: page.locator('[data-testid=StarRoundedIcon]') }),
  ).toHaveCount(1);
  const firstTrip = page.url();

  const requests: string[] = [];
  page.on('request', (request) => requests.push(request.url()));
  await times.nth(8).click();
  await expect(times.nth(8)).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByText(/24 hours later/).last()).toBeVisible();
  expect(requests.filter((url) => url.includes('/api/'))).toEqual([]);

  // What the comparison promised is what the new trip shows.
  const promised = (await times.nth(8).getAttribute('aria-label')) ?? '';
  const [time = '', , ...rest] = promised.replace(', best time', '').split(', ');
  const [route = '', ...risk] = rest;
  await page.getByRole('button', { name: 'Plan for this time' }).click();
  await expect(page).not.toHaveURL(firstTrip);
  await expect(routeCards(page).first()).toContainText(route);
  for (const part of risk) await expect(routeCards(page).first()).toContainText(part);
  await expect(times.first()).toHaveAttribute(
    'aria-label',
    new RegExp(`^${time}, planned`),
  );

  await page.goBack();
  await expect(page).toHaveURL(firstTrip);
  await expect(times).toHaveCount(9);
});

test('results still work when later departures cannot be checked', async ({ page }) => {
  let fail = true;
  await page.route('**/departures?*', (route) =>
    fail ? route.fulfill({ status: 500, body: 'oops' }) : route.continue(),
  );
  await planTrip(page);
  await expect(page.getByText('Later departures couldn’t be checked.')).toBeVisible();
  await expect(routeCards(page)).toHaveCount(3);
  fail = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(departureTimes(page).getByRole('button')).toHaveCount(9);
});

test('a trip too long for 10 miles offers 25', async ({ page }) => {
  await page.goto('/?interval=10');
  await choosePlace(page, 'Origin', 'New York');
  await choosePlace(page, 'Destination', 'Los Angeles');
  await page.getByLabel('Load weight').fill('30000');
  await page.getByRole('button', { name: 'Compare routes' }).click();
  await page.getByRole('button', { name: 'Check every 25 miles' }).click();
  await expect(routeCards(page)).toHaveCount(3);
});

test('an expired link explains itself', async ({ page }) => {
  await page.goto('/trips/00000000-0000-0000-0000-000000000000');
  await expect(page.getByText("This trip doesn't exist or has expired.")).toBeVisible();
  await page.getByRole('button', { name: 'Plan a new trip' }).click();
  await expect(page.getByRole('heading', { name: 'Plan your trip' })).toBeVisible();
});

test('a failed heatmap leaves the routes usable', async ({ page }) => {
  await page.route('**/heatmap', (route) => route.fulfill({ status: 502, body: '' }));
  await planTrip(page);
  await expect(routeCards(page)).toHaveCount(3);
  await expect(page.getByText('The heatmap couldn’t load.')).toBeVisible();
});

test('routes still show when the background map is down', async ({ page }) => {
  await page.unroute('https://tiles.openfreemap.org/**');
  await page.route('https://tiles.openfreemap.org/**', (route) => route.abort());
  await planTrip(page);
  await expect(page.getByText('The background map couldn’t load.')).toBeVisible();
  await expect(page.getByLabel('Truck position at the selected time')).toBeVisible();
});

test('changing the theme keeps the trip on the map', async ({ page }) => {
  await planTrip(page);
  await expect(recommendation(page)).toBeVisible();
  await page.getByRole('button', { name: 'Switch to dark theme' }).click();
  await expect(page.getByLabel('Truck position at the selected time')).toBeVisible();
  await expect(page.getByRole('button', { name: /^Route A .* min$/ })).toBeVisible();
});

test('route labels stay behind the weather panel', async ({ page }) => {
  await planTrip(page);
  const label = page.getByRole('button', { name: /^Route C .* min$/ });
  const title = page.getByRole('heading', { name: 'Weather along the trip' });
  await expect(label).toBeVisible();
  await page.waitForTimeout(1000); // The map is still flying to the trip.

  const from = await label.boundingBox();
  const to = await title.boundingBox();
  if (!from || !to) throw new Error('Nothing to measure');
  // Drag the map until the label is where the panel's title is.
  const start = { x: 1180, y: 60 };
  await page.mouse.move(start.x, start.y);
  await page.mouse.down();
  await page.mouse.move(start.x + to.x - from.x, start.y + to.y - from.y, { steps: 12 });
  await page.waitForTimeout(300);
  await page.mouse.up();
  await expect
    .poll(async () => Math.abs(((await label.boundingBox())?.y ?? 0) - to.y))
    .toBeLessThan(25);

  const covered = await title.evaluate((node) => {
    const box = node.getBoundingClientRect();
    const top = document.elementFromPoint(box.x + 20, box.y + box.height / 2);
    return top !== node;
  });
  expect(covered).toBe(false);
});

test('Back returns to the form as it was sent', async ({ page }) => {
  await planTrip(page);
  await expect(recommendation(page)).toBeVisible();
  await page.goBack();
  await expect(page.getByLabel('Origin', { exact: true })).toHaveValue('Chicago, IL');
  await expect(page.getByLabel('Load weight')).toHaveValue('42,000');
});

test('typed text without a chosen place is kept and explained', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Origin', { exact: true }).fill('Chicago');
  await page.getByLabel('Load weight').click();
  await page.getByRole('button', { name: 'Compare routes' }).click();
  await expect(page.getByLabel('Origin', { exact: true })).toHaveValue('Chicago');
  await expect(page.getByText('Choose an origin from the list.')).toBeVisible();
});

test('editing a chosen place clears the old choice', async ({ page }) => {
  await planTrip(page);
  await page.getByRole('button', { name: 'Edit' }).click();
  await page.getByLabel('Origin', { exact: true }).fill('Chicago somewhere else');
  await page.getByRole('button', { name: 'Compare routes' }).click();
  await expect(page.getByText('Choose an origin from the list.')).toBeVisible();
});

test('a busy weather service is waited out', async ({ page }) => {
  let attempts = 0;
  await page.route('**/analysis?*', (route) =>
    ++attempts === 1
      ? route.fulfill({
          status: 503,
          headers: { 'Retry-After': '2' },
          json: { error: { code: 'provider_busy', message: 'Busy.', fields: {} } },
        })
      : route.continue(),
  );
  await planTrip(page);
  await expect(page.getByText('The weather service is busy.')).toBeVisible();
  await expect(routeCards(page)).toHaveCount(3);
  expect(attempts).toBe(2);
});

test('the map stays usable on a phone held sideways', async ({ page }) => {
  await page.setViewportSize({ width: 740, height: 360 });
  await planTrip(page);
  await expect(recommendation(page)).toBeVisible();
  const map = await page.getByRole('region', { name: 'Route map' }).boundingBox();
  expect(map?.height).toBeGreaterThan(200);
});

for (const colorScheme of ['light', 'dark'] as const) {
  test(`has no accessibility problems in ${colorScheme} mode @phone`, async ({
    page,
  }) => {
    await page.emulateMedia({ colorScheme });
    const check = async () => {
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map(({ id, nodes }) => [id, nodes[0]?.html])).toEqual([]);
    };
    await page.goto('/');
    await expect(page.locator('.maplibregl-ctrl-attrib')).toBeVisible();
    await page.getByRole('button', { name: 'Compare routes' }).click();
    await check();
    await planTrip(page);
    await page.getByRole('button', { name: /^Mile 100 / }).click();
    await expect(page.locator('.maplibregl-popup')).toBeVisible();
    await check();
  });
}

test('the whole trip is in view, and stays so when the map grows @phone', async ({
  page,
}) => {
  const ends = page.locator('.map-stop');
  const expectBothEndsApart = async () => {
    const map = await page.getByRole('region', { name: 'Route map' }).boundingBox();
    if (!map) throw new Error('No map');
    await expect
      .poll(async () => {
        const boxes = await Promise.all([0, 1].map((i) => ends.nth(i).boundingBox()));
        const inside = boxes.every(
          (box) => box && box.y >= map.y && box.y + box.height <= map.y + map.height,
        );
        const apart = Math.abs((boxes[0]?.x ?? 0) - (boxes[1]?.x ?? 0));
        return inside && apart > map.width * 0.45;
      })
      .toBe(true);
  };
  await planTrip(page);
  await expectBothEndsApart();
  // Opening a shared link lays the page out before the results arrive.
  await page.reload();
  await expectBothEndsApart();

  const toggle = page.getByRole('button', { name: 'Show more map' });
  if (await toggle.isVisible()) {
    await toggle.click();
    await expectBothEndsApart();
  }
});
