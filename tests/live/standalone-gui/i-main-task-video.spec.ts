// Gate 3: the main task on film (load -> location -> time offset -> plate solve -> results -> save) at 1180x880.
// Playwright records the real-time .webm; screenshots taken through the flow become the short GIF (gate3.py drops
// the frames of the wait, so a long solve is shortened).
import { OUT, area, expect, fs, loadedLine, openPage, openStep, path, startServer, test, typePath } from './helpers/gate3';

const A = area('i');
const dir = (sub: string) => `${A.photos}/${sub}`;
const pace = (ms = 900) => new Promise((r) => setTimeout(r, ms));   // film pacing only: never a wait for a state

test('i-main-task-video', async ({ browser }) => {
  const srv = await startServer('i', []);
  const videoDir = path.join(OUT, 'video-raw'), frames = path.join(OUT, 'gif-frames');
  for (const d of [videoDir, frames]) { fs.rmSync(d, { recursive: true, force: true }); fs.mkdirSync(d, { recursive: true }); }
  const w = await openPage(browser, { video: videoDir });
  const page = w.page;
  let on = true, k = 0;
  const film = (async () => {
    while (on) {
      await page.screenshot({ path: path.join(frames, String(k++).padStart(4, '0') + '.png') }).catch(() => {});
      await new Promise((r) => setTimeout(r, 350));
    }
  })();
  try {
    await page.goto(srv.url);
    await expect(loadedLine(page)).toHaveText('Nothing loaded yet.');
    await pace(1200);
    await typePath(page, dir('nightA'));
    await pace();
    await page.getByRole('button', { name: 'Use', exact: true }).click();
    await expect(loadedLine(page)).toHaveText(/^Loaded: nightA · 2 photos/);
    await pace(1200);
    await page.locator('#locText').fill('32.6064, -116.3239, 1100');
    await page.getByRole('button', { name: 'Preview', exact: true }).click();
    await expect(page.locator('#locSummary')).toContainText('will get this location');
    await page.getByLabel('Site name').fill('Tierra del Sol');
    await pace();
    await page.getByRole('button', { name: 'Save location', exact: true }).click();
    await expect(page.locator('#st1')).toContainText('Tierra del Sol');
    await pace(1200);
    await openStep(page, /2\. Time/);
    await page.getByLabel('Offset').fill('+2559d11h08m');
    await page.getByLabel('Offset').press('Tab');
    await pace();
    await openStep(page, /3\. Plate solve/);
    await pace(600);
    await page.getByRole('button', { name: 'Plate solve', exact: true }).click();
    await expect(page.locator('#solveinfo')).toContainText('Done: 2 of 2 solved', { timeout: 420_000 });
    await expect(page.locator('#rows tbody tr.click:not(.wait)')).toHaveCount(2);      // round 2: each photo saved as it finishes
    await pace(1800);
    await page.locator('#rows tbody tr.click:not(.wait)').first().click();             // the viewer with its labels
    await expect(page.locator('#vSvg text').first()).toBeVisible({ timeout: 30_000 });
    await pace(1800);
    await page.keyboard.press('Escape');
    await pace(600);
  } finally {
    on = false; await film;
    const video = page.video();
    await w.ctx.close().catch(() => {});
    if (video) fs.copyFileSync(await video.path(), path.join(OUT, 'main-task.webm'));
    await srv.stop();
  }
  expect(w.problems, 'I6').toEqual([]);
});
