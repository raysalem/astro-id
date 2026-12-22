// Gate 3, spec l (the owner's sheet): one step per row of the current hand-test sheet (the TEST.md named by
// ASTRO_GATE3_SHEET; rows are table lines whose first cell is an id like "L1"). Each step does what the row says on
// the real-shape tree, from the same entry the owner uses (the bare port, the folder given on the command line), and
// asserts the row's expected words. A row without a step fails the gate: the owner never gets a row a machine could
// have failed.
import {
  ROOT, Srv, expect, fs, fwd, loadedLine, openPage, openStep, path, startServer, test,
} from './helpers/gate3';
import { Page } from '@playwright/test';

const A = path.join(ROOT, 'l');
const TREE = fwd(path.join(A, 'Photos and Videos', '2026'));
const SHEET = process.env.ASTRO_GATE3_SHEET || '';

const STEPS: Record<string, (page: Page) => Promise<void>> = {
  // L1: the night opens from the start folder in two clicks, the viewer shows its saved labels
  L1: async (page) => {
    await expect(page.locator('#folderinfo')).toContainText('No photos directly in this folder. Its subfolders');
    await page.locator('#folderinfo').getByRole('button', { name: 'tds-like', exact: true }).click();
    await expect(loadedLine(page)).toHaveText(/Loaded: tds-like · 12 photos/);
    await page.getByRole('button', { name: 'Open it' }).click();
    await expect(loadedLine(page)).toHaveText(/Loaded: astro · 18 photos/);
    await page.locator('#rows tbody tr.click:not(.wait)').first().click();
    await expect(page.locator('#vSvg text').first()).toBeVisible({ timeout: 30_000 });
    await page.keyboard.press('ArrowRight');
    await expect(page.locator('#vPos')).toHaveText(/2 of 18/);
    await page.keyboard.press('Escape');
    await expect(page.locator('#sv')).toBeHidden();
  },
  // L2: a new folder solves with no setup, row by row, each photo saved as it finishes
  L2: async (page) => {
    await page.getByRole('button', { name: 'Change', exact: true }).click();
    await page.locator('summary', { hasText: 'Type a folder path instead' }).click();
    await page.getByLabel('Folder path').fill(`${TREE}/big pine -palisades glacier`);
    await page.getByRole('button', { name: 'Use', exact: true }).click();
    await expect(loadedLine(page)).toHaveText(/Loaded: big pine -palisades glacier · 4 photos/);
    await expect(page.locator('#st2')).toHaveText(/^camera clock right ±15 min/);
    await openStep(page, /3\. Plate solve/);
    // 0.4.0: the three daytime shots (1/250 s) are skipped before the solve, each with "Solve it"
    await expect(page.locator('#skipinfo')).toContainText('3 of 4 photos are skipped');
    await expect(page.locator('#rows tbody tr.skip')).toHaveCount(3);
    await expect(page.locator('#rows tbody tr.skip').first()).toContainText('not a night-sky photo (1/250 s exposure)');
    await page.getByRole('button', { name: 'Plate solve', exact: true }).click();
    await expect(page.locator('#solveinfo')).toContainText(/Done: 1 of 1 solved/, { timeout: 300_000 });
    await expect(page.locator('#rows tbody tr.click:not(.wait)')).toHaveCount(1);
    await expect(page.locator('#rows tbody tr.skip')).toHaveCount(3);
    await expect(page.locator('#rows tbody')).toContainText('saved');
    // 0.7.0 owner "share your calibration notes in the viewer": the solve's details are kept with the labels
    await page.locator('#rows tbody tr.click:not(.wait)').first().click();
    await expect(page.locator('#vCal')).toBeVisible({ timeout: 30_000 });
    await page.locator('#vDebugBtn').click();
    await expect(page.locator('#vCalBody')).toContainText(/Solved by/);
    await expect(page.locator('#vCalBody')).toContainText(/Grade/);
    // 0.12.8 owner "the debug should be tiered": What happened is shown, Steps and Fine details are folds
    await expect(page.locator('#vDbgWhat')).toBeVisible();
    await expect(page.locator('#vDbgWhat')).toContainText(/Solved/);
    // 0.8.0 owner "a rationale for each photo ... debuggable": the steps in order, and Copy debug info
    await page.locator('#vDbgSteps > summary').click();
    await expect(page.locator('#vCalBody ol.cal li').first()).toBeVisible();
    await expect(page.locator('#vCalCopy')).toBeVisible();
    // 0.8.2 owner: one column per kind instead of "0 object tags · 14 found"
    await expect(page.locator('#rows thead')).toContainText('Moon & planets');
    await expect(page.locator('#rows tbody')).not.toContainText('object tag');
    await page.keyboard.press('Escape');
  },
  // L3: Previous runs: one entry per folder, "parent › name", its state in words, one Open
  L3: async (page) => {
    await page.reload();
    const btn = page.getByRole('button', { name: 'Change', exact: true });
    if (await btn.isVisible()) await btn.click();
    const runs = page.locator('#recentList');
    await expect(runs).toContainText('2026 › big pine -palisades glacier');
    await expect(runs).toContainText('4 photos · solved 1 of 4');
    await expect(runs.locator('.li', { hasText: /tds-like › astro(?!-)/ })).toContainText('18 photos · solved 15 of 18 · location and time saved');
  },
};

let srv: Srv;
test.afterEach(async () => { if (srv) await srv.stop(); });

test('l: every row of the owner sheet, done by machine first', async ({ browser }) => {
  test.setTimeout(900_000);
  expect(SHEET, 'ASTRO_GATE3_SHEET names the TEST.md of this release').not.toBe('');
  const rows = [...fs.readFileSync(SHEET, 'utf8').matchAll(/^\|\s*(L\d+)\s*\|/gm)].map((m) => m[1]);
  expect(rows.length).toBeGreaterThan(0);
  expect(rows.filter((r) => !STEPS[r]), 'rows with no gate step').toEqual([]);
  srv = await startServer('l', [TREE]);
  const w = await openPage(browser, { width: 1480, height: 1100 });
  await w.page.goto(srv.url);
  for (const id of rows) await test.step(id, () => STEPS[id](w.page));
  expect(w.problems).toEqual([]);
  await w.ctx.close();
});
