// Gate 3, spec j (real shape): a fresh profile on the real-shape tree (fixtures/realshape.py). Every step asserts
// the text the user reads, and a truth oracle compares the page with the disk: no write outside the allowed set.
// Owner decisions: 2026-12-05 "astro-id is not an organizer; it works on one folder at a time" (no album control,
// a load is never recursive); 2026-11-20 and 2026-12-05 "time offset defaults to 0" (never "not set yet").
import {
  ROOT, Srv, expect, fs, fwd, loadFolder, loadedLine, openPage, openStep, path, probeRows, probeState, startServer,
  test, typePath, writeProbe,
} from './helpers/gate3';

const A = path.join(ROOT, 'j');
const TREE = path.join(A, 'Photos and Videos', '2026');
const T = fwd(TREE);
const DATA = path.join(A, 'data');
const LONG = fs.readdirSync(TREE).find((n) => n.length >= 100)!;

/** Every file under the tree with its size (the truth oracle's view of the disk). */
function disk(): Map<string, number> {
  const out = new Map<string, number>();
  const walk = (d: string) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) walk(p); else out.set(fwd(path.relative(TREE, p)), fs.statSync(p).size);
    }
  };
  walk(TREE);
  return out;
}
/** What may change: the folder's astro-id.json, sidecars (<photo>.astro-id.json), and Export's -annotated copies. */
const allowed = (f: string) => /(^|\/)astro-id\.json$/.test(f) || /\.astro-id\.json$/.test(f) || /-annotated\//.test(f);

let srv: Srv;
test.afterEach(async () => { if (srv) await srv.stop(); });

test('j: the real-shape tree, one folder at a time, with the disk as the oracle', async ({ browser }) => {
  test.setTimeout(900_000);
  const before = disk();
  srv = await startServer('j', [], { data: DATA });
  const w = await openPage(browser, { width: 1480, height: 1100 });
  const page = w.page;
  await page.goto(srv.url);
  await probeState(page, 'j', 'entry', { shot: 'j-entry', variants: true });

  // decision 2026-12-05: not an organizer: no album control anywhere
  await expect(page.locator('#albBox')).toHaveCount(0);
  await expect(page.getByText(/album/i).filter({ visible: true })).toHaveCount(0);

  // j1: the parent, typed in each form people copy it in; 12 photos directly in it, never its subfolders
  const win = TREE.split('/').join('\\');
  for (const form of [`${win}\\tds-like`, `${T}/tds-like`, `${win}\\tds-like\\`, `"${win}\\tds-like"`]) {
    await loadFolder(page, form, /Loaded: tds-like · 12 photos/);
  }
  // j2: the night is in the subfolder: named, one click away; time offset 0 by default (decision 2026-11-20/12-05)
  await expect(page.locator('#folderinfo')).toContainText('The solved night is in the subfolder astro.');
  await expect(page.locator('#st2')).toHaveText(/^camera clock right ±15 min/);
  await expect(page.locator('#st2')).not.toContainText('not set');
  await page.getByRole('button', { name: 'Open it' }).click();

  // j3: the night: its own setup, its saved labels, no new solve
  await expect(loadedLine(page)).toHaveText(/Loaded: astro · 18 photos/);
  await expect(page.locator('#st1')).toContainText('Tierra del Sol');
  await expect(page.locator('#st2')).toContainText('+2559d11h08m');
  await expect(page.locator('#rows tbody tr.click:not(.wait)')).toHaveCount(15);          // 15 saved, 3 never solved
  await expect(page.locator('#rows tbody tr.wait')).toHaveCount(3);
  // the viewer draws the labels saved by an earlier session, at screen size
  await page.locator('#rows tbody tr.click:not(.wait)').first().click();
  await expect(page.locator('#sv')).toBeVisible();
  await expect(page.locator('#vSvg text').first()).toBeVisible({ timeout: 30_000 });
  await probeState(page, 'j', 'viewer', { shot: 'j-viewer', variants: true });
  // labels are laid out at screen size at every width: after a resize they are redrawn for the new width, and the
  // text stays readable (at least 11 CSS px) on a phone
  for (const wd of [390, 1180, 1480]) {
    await page.setViewportSize({ width: wd, height: 900 });
    await expect.poll(() => page.evaluate(() => Math.abs(Number((document.getElementById('vSvg') as any).dataset.w)
      - (document.getElementById('vImg') as HTMLImageElement).clientWidth))).toBeLessThanOrEqual(3);
    const px = await page.evaluate(() => Math.min(...[...document.querySelectorAll('#vSvg text')]
      .map((t) => t.getBoundingClientRect().height)));
    expect(px).toBeGreaterThanOrEqual(11);
    await page.screenshot({ path: path.join(process.env.ASTRO_GATE3_OUT || path.join(ROOT, 'out'), 'shots', `j-viewer-settled-${wd}.png`) });
  }
  await page.setViewportSize({ width: 1480, height: 1100 });
  await page.keyboard.press('Escape');
  await expect(page.locator('#sv')).toBeHidden();

  // j4: an export folder is not a night
  await loadFolder(page, `${T}/tds-like/astro-annotated`, /Loaded: astro-annotated · \d+ photos/);
  await expect(page.locator('#folderinfo')).toContainText('This is an Export folder (labeled copies).');

  // j5: phone photos carry their own GPS: offered, nothing written by the load
  await loadFolder(page, `${T}/tds-like/phone`, /Loaded: phone · 7 photos/);
  await expect(page.locator('#st1')).toHaveText(/the photos have their own GPS: use it/);
  await openStep(page, /1\. Location/);
  await expect(page.locator('#photoGps')).toContainText(/Use the photos' own GPS: 32\.61\d+, -116\.33\d+ \(7 photos\)/);
  expect(fs.existsSync(path.join(TREE, 'tds-like', 'phone', 'astro-id.json'))).toBe(false);

  // j6: not a sky: the solve fails politely, one plain reason per row, no traceback
  await loadFolder(page, `${T}/sam and alex's wedding`, /Loaded: sam and alex's wedding · 3 photos/);
  await openStep(page, /3\. Plate solve/);
  await page.getByRole('button', { name: 'Plate solve', exact: true }).click();
  await expect(page.locator('#solveinfo')).toContainText(/Done: 0 of 3 solved/, { timeout: 300_000 });
  await expect(page.locator('#rows tbody td.reject')).toHaveCount(3);
  expect(fs.readFileSync(path.join(A, 'server.log'), 'utf8')).not.toMatch(/Traceback/);

  // j7: the long name wraps (no sideways scroll at 390); a folder with only Thumbs.db holds no photos
  await loadFolder(page, `${T}/${LONG}`, /· 1 photo/);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.setViewportSize({ width: 1480, height: 1100 });
  await typePath(page, `${T}/only-thumbs`);
  await page.getByRole('button', { name: 'Use', exact: true }).click();
  await expect(page.locator('#loadinfo')).toContainText('No photos in that folder.');

  // previous runs: one entry per folder, parent › name, its state in words; no entry for only-thumbs
  await page.reload();
  const runs = page.locator('#recentList');
  await expect(runs).toContainText('tds-like › astro');
  await expect(runs).toContainText('18 photos · solved 15 of 18 · location and time saved');
  await expect(runs).not.toContainText('only-thumbs');
  // a known folder in one click from a fresh page: Open on its previous run gives the night with its labels
  await runs.locator('.li', { hasText: /tds-like › astro(?!-)/ }).getByRole('button', { name: 'Open' }).click();
  await expect(loadedLine(page)).toHaveText(/Loaded: astro · 18 photos/);
  await expect(page.locator('#sv')).toBeVisible();
  await probeState(page, 'j', 'reopened', { shot: 'j-reopened', variants: true });

  // j8: the truth oracle: nothing outside the allowed set was written or changed
  const after = disk();
  const changed = [...after].filter(([f, n]) => before.get(f) !== n).map(([f]) => f).filter((f) => !allowed(f));
  const gone = [...before.keys()].filter((f) => !after.has(f));
  expect({ changed, gone }).toEqual({ changed: [], gone: [] });
  expect(w.problems).toEqual([]);
  writeProbe('j');
  expect(probeRows.filter((r) => r.spec === 'j' && !r.pass).map((r) => `${r.state}-${r.width}: ${r.fail}`)).toEqual([]);
  await w.ctx.close();
});
