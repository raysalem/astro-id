// Gate 3, spec p (owner batch 2026-12-06, 0.4.0): the version id, the "Faintest star" menu, the place search and the
// daytime skip, on the real-shape tree (fixtures/realshape.py). The place search's internet call is answered by a
// route here, so the spec never needs the internet.
import {
  ROOT, Srv, expect, fwd, loadFolder, openPage, openStep, path, startServer, test,
} from './helpers/gate3';

const A = path.join(ROOT, 'p');
const TREE = fwd(path.join(A, 'Photos and Videos', '2026'));
const NIGHT = `${TREE}/tds-like/astro`;
const PALI = `${TREE}/big pine -palisades glacier`;
const DATA = path.join(A, 'data');

let srv: Srv;
test.afterEach(async () => { if (srv) await srv.stop(); });

test('p: version id; Faintest star cuts star names only; a typed place name finds places and opens Google Maps on it; daytime shots skip', async ({ browser }) => {
  test.setTimeout(900_000);
  srv = await startServer('p', [], { data: DATA });
  const w = await openPage(browser, { width: 1480, height: 1100 });
  const page = w.page;
  await page.goto(srv.url);
  await expect(page.locator('#appVersion')).toHaveText(/^astro-id-\d+\.\d+\.\d+(-[0-9a-f]{4,40}\+?)?$/);

  // daytime skip: 3 of 4 skipped before the solve; Solve it brings one back, Skip sends it out again
  await loadFolder(page, PALI, /big pine -palisades glacier · 4 photos/);
  await openStep(page, /3\. Plate solve/);
  await expect(page.locator('#skipinfo')).toContainText('3 of 4 photos are skipped');
  await page.locator('#rows tbody tr.skip').first().getByRole('button', { name: 'Solve it' }).click();
  await expect(page.locator('#skipinfo')).toContainText('2 of 4 photos are skipped');
  await page.locator('#rows tbody tr:not(.skip)').filter({ hasText: 'DSC07802' }).getByRole('button', { name: 'Skip' }).click();
  await expect(page.locator('#skipinfo')).toContainText('3 of 4 photos are skipped');

  // 0.5.0 owner "more metrics ... able to sort": Exposure, ISO and Lens columns; a header click sorts, again reverses
  const firstName = async () => (await page.locator('#rows tbody tr td.fname').first().innerText()).trim();
  await expect(page.locator('#rows tbody tr').filter({ hasText: 'DSC07802' })).toContainText(/1\/250 s.*100.*24 mm f\/8/s);
  const night = (await page.locator('#rows tbody tr:not(.skip) td.fname').first().innerText()).trim();
  await page.locator('#rows th[data-sort="exp"]').click();
  await expect(page.locator('#rows th[data-sort="exp"]')).toHaveAttribute('aria-sort', 'ascending');
  expect(await firstName(), 'shortest exposure first: a daytime shot').toMatch(/DSC0780[234]/);
  await page.locator('#rows th[data-sort="exp"]').click();
  await expect(page.locator('#rows th[data-sort="exp"]')).toHaveAttribute('aria-sort', 'descending');
  expect(await firstName(), 'longest exposure first: the night frame').toBe(night);
  await page.locator('#rows th[data-sort="exp"]').click();          // third click: folder order again
  await expect(page.locator('#rows th[data-sort="exp"]')).toHaveAttribute('aria-sort', 'none');

  // place search: a name lists places (answered here), a pick fills the box and previews it; Google Maps searches the name
  let asked: any = null;
  await page.route('**/api/local/geocode', async (r) => {
    asked = r.request().postDataJSON();
    await r.fulfill({ json: { places: [{ name: 'Palisade Glacier, Inyo County, California, United States', short: 'Palisade Glacier', lat: 37.100255, lon: -118.508571 }] } });
  });
  await openStep(page, /1\. Location/);
  await page.locator('#locText').fill('palisade glacier');
  await page.locator('#locCheck').click();
  await expect(page.locator('#placeList')).toContainText('Palisade Glacier, Inyo County');
  expect(asked.text).toBe('palisade glacier');
  const pop = page.waitForEvent('popup');
  await page.locator('#placeList').getByRole('button', { name: /Search Google Maps/ }).click();
  const maps = await pop;
  expect(maps.url()).toContain('google.com/maps/search/palisade%20glacier');
  await maps.close();
  await page.locator('#placeList').getByRole('button', { name: /Palisade Glacier, Inyo/ }).click();
  await expect(page.locator('#locText')).toHaveValue('37.100255, -118.508571');
  await expect(page.locator('#locName')).toHaveValue('Palisade Glacier');

  // Faintest star: on a solved night, the Stars group is on; 1 leaves fewer names than 4.5, planets and DSOs stay
  await loadFolder(page, NIGHT, /astro · 18 photos/);
  await openStep(page, /3\. Plate solve/);
  await page.getByRole('button', { name: /^Solve the \d+ photos? left$/ }).click();
  await expect(page.locator('#solveinfo')).toContainText(/Done: \d+ of \d+ solved/, { timeout: 420_000 });
  await page.locator('#rows tbody tr.click:not(.wait)').first().click();
  await expect(page.locator('#sv')).toBeVisible();
  await expect(page.locator('#vStarMag')).toBeEnabled();              // 0.8.1: Stars start on
  const names = async () => Number(/(\d+) names?/.exec((await page.locator('#vMeta').innerText()))?.[1] ?? -1);
  await expect.poll(names).toBeGreaterThan(0);
  const all = await names();                                       // Stars on
  await page.locator('#vGroups input[data-vg="star"]').uncheck();
  await expect(page.locator('#vStarMag')).toBeDisabled();
  await expect.poll(names, 'the star names go').toBeLessThan(all);
  const off = await names();                                       // Stars off
  await page.locator('#vGroups input[data-vg="star"]').check();
  await expect(page.locator('#vStarMag')).toBeEnabled();
  await expect.poll(names, 'the named stars are drawn again').toBe(all);
  await page.locator('#vStarMag').selectOption('1');
  await expect.poll(names).toBeLessThan(all);
  expect(await names(), 'planets, constellations and deep-sky names stay').toBeGreaterThanOrEqual(off);
  await page.locator('#vStarMag').selectOption('4.5');
  await expect.poll(names).toBe(all);
  expect(w.problems.filter((p) => !/status of 404/.test(p))).toEqual([]);
  await w.ctx.close();
});
