// Gate 3, spec o (bug hunt 2): what the page shows for R2-03, R2-08 and R2-09, on the real-shape tree
// (fixtures/realshape.py). Replaces the source-text Node checks for these ids.
import {
  ROOT, Srv, expect, fwd, loadFolder, openPage, openStep, path, startServer, test,
} from './helpers/gate3';

const A = path.join(ROOT, 'o');
const TREE = fwd(path.join(A, 'Photos and Videos', '2026'));
const NIGHT = `${TREE}/tds-like/astro`;
const MOON = `${TREE}/blood moon`;
const DATA = path.join(A, 'data');

let srv: Srv;
test.afterEach(async () => { if (srv) await srv.stop(); });

test('o: R2-08 Apply tag with the box off, R2-03 a time change after and during a solve, R2-09 a new load resets the viewer choices', async ({ browser }) => {
  test.setTimeout(900_000);
  srv = await startServer('o', [], { data: DATA });
  const w = await openPage(browser, { width: 1480, height: 1100 });
  const page = w.page;
  await page.goto(srv.url);
  await loadFolder(page, NIGHT, /astro · 18 photos/);
  await openStep(page, /3\. Plate solve/);
  await page.getByRole('button', { name: /^Solve the \d+ photos? left$/ }).click();
  await expect(page.locator('#solveinfo')).toContainText(/Done: \d+ of \d+ solved/, { timeout: 420_000 });

  // R2-08 / C01: the box "tag review/reject" is off (the default): the button says what to do, never "nothing flagged"
  const flagged = await page.evaluate(() => {
    const t = document.querySelector('#cullinfo')?.textContent || '';
    const m = /review (\d+) · reject (\d+)/.exec(t) || /review (\d+).*reject (\d+)/.exec(t);
    return m ? Number(m[1]) + Number(m[2]) : -1;
  });
  await openStep(page, /Culling/);
  await expect(page.locator('#reviewTag')).not.toBeChecked();
  await page.getByRole('button', { name: 'Apply tag', exact: true }).click();
  expect(flagged, 'the fixture night has frames culled review or reject').toBeGreaterThan(0);
  await expect(page.locator('#reviewinfo')).toHaveText(new RegExp(`^Tick "tag review/reject" to tag the ${flagged} flagged frames?, then Apply tag again\.$`));

  // R2-03 after a solve: the time changes, the page says the saved labels used the old clock
  await openStep(page, /2\. Time/);
  await page.getByLabel('Offset').fill('+2559d12h08m');
  await page.getByLabel('Offset').press('Tab');
  await expect(page.locator('#solveinfo')).toHaveText('The time changed after these photos were solved: their labels use the old clock. Plate solve again to use the new one.');
  await expect(page.locator('#solve')).toHaveText('Plate solve again');

  // R2-03 during a solve: the change is refused and the field goes back to the run's offset
  await openStep(page, /3\. Plate solve/);
  await page.locator('#solve').click();
  await expect(page.getByRole('button', { name: 'Stop', exact: true })).toBeVisible();
  await openStep(page, /2\. Time/);
  await page.getByLabel('Offset').fill('+1h');
  await page.getByLabel('Offset').press('Tab');
  await expect(page.locator('#offsetMsg')).toHaveText('Wait for the plate solve to end (or Stop it), then change the time.');
  await expect(page.getByLabel('Offset')).toHaveValue('+2559d12h08m');
  await page.getByRole('button', { name: 'Stop', exact: true }).click();
  await expect(page.locator('#solveinfo')).toContainText(/Stopped: \d+ of \d+ solved/, { timeout: 300_000 });

  // R2-09: viewer choices made here (confidence 30) do not follow into a folder with no setup of its own
  await page.locator('#rows tbody tr.click:not(.wait)').first().click();
  await expect(page.locator('#vScore')).toBeVisible({ timeout: 30_000 });
  await page.locator('#vScore').evaluate((e) => { (e as HTMLInputElement).value = '30'; e.dispatchEvent(new Event('input', { bubbles: true })); });
  await expect(page.locator('#exWhat')).toContainText('confidence ≥ 30');
  await page.keyboard.press('Escape');
  await loadFolder(page, MOON, /blood moon · 5 photos/);
  await expect(page.locator('#exWhat')).not.toContainText('≥ 30');
  await expect(page.locator('#exWhat')).toContainText('confidence ≥ 65');
  await page.reload();
  await expect(page.locator('#exWhat')).toContainText('confidence ≥ 65');
  expect(w.problems).toEqual([]);
  await w.ctx.close();
});
