// Gate 3: the dirty-profile pass, adapted (this page has no service worker and no login):
//   open loads nothing by itself (U11) · F5 keeps the loaded folder without loading it again (I9) · the load box
//   opened and closed changes nothing · a second, clean browser sees the same loaded folder (I13) · a fast switch
//   from folder A to folder B on a slow API shows no rows of A under B (I8), also when the answers arrive out of
//   order · unsaved results and a reload (the brief's "dirty" state) · the status line always says what is loaded (U7).
import { EXTRA, path, area, closeLoadBox, expect, loadFolder, loadedLine, openLoadBox, openPage, openPhotos, probeRows, probeState, setOffset,
  solveAndWait, startServer, test, typePath, writeJson, writeProbe, Sheet } from './helpers/gate3';

const A = area('h');
const dir = (sub: string) => `${A.photos}/${sub}`;
const STATUS = /^(Nothing loaded yet\.|Loading\.\.\.|Loaded: .+ · \d+ photos?( ✓)?)$/;

test('h-dirty-profile', async ({ browser }) => {
  const sheet = new Sheet('h');
  const srv = await startServer('h', []);
  const w = await openPage(browser);
  const page = w.page;
  const P = () => page;
  const lines: string[] = [];
  const facts: Record<string, unknown> = {};
  const rowNames = () => page.locator('#loc tbody tr td:nth-child(3)').evaluateAll((tds) => tds.map((t) => ((t as HTMLElement).innerText || '').split('\n')[0].trim()));
  const note = async () => { const t = await loadedLine(page).innerText(); lines.push(t); return t; };
  try {
    await sheet.row('D0 first paint on a slow start (api/state 1.5 s): no Facet controls or wording before the mode is known', P, async () => {
      await page.route('**/api/state', async (route) => { await new Promise((r) => setTimeout(r, 1500)); await route.continue(); });
      await page.goto(srv.url, { waitUntil: 'domcontentloaded' });
      await expect(page.getByRole('heading', { name: /Astro/ })).toBeVisible();
      const first = { line: await loadedLine(page).innerText(), badge: await page.locator('#appVersion').innerText(),
        text: (await page.locator('main').innerText()).split('\n').map((l) => l.trim()).filter(Boolean),
        albumSelectShown: await page.getByLabel('Album', { exact: true }).isVisible(), pageH: await page.evaluate(() => document.documentElement.scrollHeight) };
      await page.screenshot({ path: path.join(EXTRA, 'x3-first-paint-before-state.png') });
      await expect(loadedLine(page)).toHaveText('Nothing loaded yet.');
      await page.unroute('**/api/state');
      const settled = (await page.locator('main').innerText()).split('\n').map((l) => l.trim()).filter(Boolean);
      facts.firstPaint = { first, settled };
      expect(first.text.filter((l) => /facet/i.test(l)), 'Facet wording on the first paint of the standalone page').toEqual([]);
      expect(first.albumSelectShown, 'the Facet album dropdown shows on the first paint').toBe(false);
      expect(first.text.filter((l) => /^\d\. /.test(l)), 'step titles do not change after the first paint (U16)').toEqual(settled.filter((l) => /^\d\. /.test(l)));
      return `first paint: "${first.line}", steps ${first.text.filter((l) => /^\d\. /.test(l)).length}`;
    });

    await sheet.row('D1 first open loads nothing by itself (U11, B-P1)', P, async () => {
      await page.goto(srv.url);
      await expect(loadedLine(page)).toHaveText('Nothing loaded yet.');
      await expect(page.getByRole('button', { name: 'Browse with File Explorer...' })).toBeVisible();
      await note();
      const loads = w.requests.filter((r) => /pick|recent\/load|thumb|solve|photos|albums.*load/.test(r));
      expect(loads).toEqual([]);
      await expect(page.locator('#loc tbody tr')).toHaveCount(0);
      await probeState(page, 'h', 'first-open', { widths: ['1180'] });
      return `requests on open: ${[...new Set(w.requests)].join(', ')}; status "Nothing loaded yet."`;
    });

    await sheet.row('D2 F5 keeps the loaded folder and does not load it again (I9)', P, async () => {
      await loadFolder(page, dir('nightA'), /^Loaded: nightA · 2 photos/);
      await note();
      await openPhotos(page);
      const before = await rowNames();
      const r0 = w.requests.length;
      await page.reload();
      await expect(loadedLine(page)).toHaveText(/^Loaded: nightA · 2 photos/);
      await note();
      const after = w.requests.slice(r0);
      expect(after.filter((r) => /pick\/use|recent\/load|api\/solve/.test(r)), 'no fresh load after F5').toEqual([]);
      expect(after).toContain('GET api/loaded');
      await expect(page.getByRole('button', { name: 'Browse with File Explorer...' }), 'the load box stays folded').toBeHidden();
      await openPhotos(page);
      expect(await rowNames()).toEqual(before);
      await probeState(page, 'h', 'after-reload', { widths: ['1180', '390'] });
      return `after F5: "${await loadedLine(page).innerText()}", same 2 rows; calls: ${[...new Set(after)].join(', ')}`;
    });

    await sheet.row('D3 open and close the load box ("Change"): loaded state unchanged', P, async () => {
      const before = { line: await loadedLine(page).innerText(), rows: await rowNames(), setup: await page.locator('#folderinfo').innerText() };
      const r0 = w.requests.length;
      await openLoadBox(page);
      await expect(page.getByRole('button', { name: 'Close', exact: true })).toBeVisible();
      await probeState(page, 'h', 'load-box-open-over-loaded', { widths: ['1180', '390'] });
      await closeLoadBox(page);
      await expect(page.getByRole('button', { name: 'Browse with File Explorer...' })).toBeHidden();
      expect({ line: await loadedLine(page).innerText(), rows: await rowNames(), setup: await page.locator('#folderinfo').innerText() }).toEqual(before);
      expect(w.requests.slice(r0).filter((r) => /pick|recent\/load/.test(r))).toEqual([]);
      await note();
      return `Change -> Close: line, rows and setup line identical; no load call`;
    });

    await sheet.row('D4 a clean second browser sees the same loaded folder (I13)', P, async () => {
      const w2 = await openPage(browser);
      await w2.page.goto(srv.url);
      await expect(loadedLine(w2.page)).toHaveText(/^Loaded: nightA · 2 photos/);
      const t = await loadedLine(w2.page).innerText();
      await w2.ctx.close();
      return `fresh context (no stored state): "${t}"`;
    });

    await sheet.row('D5 fast switch A -> B on a slow API (1.5 s): no rows of A under B (I8)', P, async () => {
      await page.route('**/api/pick/use', async (route) => { await new Promise((r) => setTimeout(r, 1500)); await route.continue(); });
      await openPhotos(page);
      await typePath(page, dir('nightB'));
      const resp = page.waitForResponse((r) => r.url().endsWith('api/pick/use'));
      await page.getByRole('button', { name: 'Use', exact: true }).click();
      await expect(loadedLine(page)).toHaveText('Loading...');
      const during = { line: await note(), rows: await rowNames(), aboutLine: await page.locator('#loadedName').innerText(), setup: (await page.locator('#folderinfo').innerText()).slice(0, 80) };
      facts.duringSwitch = during;
      await resp;
      await expect(loadedLine(page)).toHaveText(/^Loaded: nightB · 3 photos/);
      await note();
      await openPhotos(page);
      const rows = await rowNames();
      expect(rows.filter((n) => /^0[12]-/.test(n)), 'no nightA rows once B is loaded').toEqual([]);
      expect(rows.length).toBe(3);
      await page.unroute('**/api/pick/use');
      await probeState(page, 'h', 'after-switch', { widths: ['1180'] });
      // strict I8: the old rows are flushed at once, not left under "Loading..."
      expect(during.rows.filter((n) => /^0[12]-/.test(n)), `I8 strict: rows of A still listed while the line says "${during.line}" (about line: "${during.aboutLine}")`).toEqual([]);
      return `during the wait: "${during.line}", rows ${JSON.stringify(during.rows)}; after: 3 rows of B only`;
    });

    await sheet.row('D6 two quick loads, answers out of order: the page shows what the server holds', P, async () => {
      // A is asked first and answers late; B is asked second and answers first
      await page.route('**/api/pick/use', async (route) => {
        const late = /nightA/.test(route.request().postData() || '');
        const resp = await route.fetch();
        await new Promise((r) => setTimeout(r, late ? 2500 : 200));
        await route.fulfill({ response: resp });
      });
      await typePath(page, dir('nightA'));
      const both = [page.waitForResponse((r) => r.url().endsWith('api/pick/use') && /nightA/.test(r.request().postData() || '')),
        page.waitForResponse((r) => r.url().endsWith('api/pick/use') && /nightB/.test(r.request().postData() || ''))];
      await page.getByRole('button', { name: 'Use', exact: true }).click();
      const second = await page.getByLabel('Folder path').isVisible() && await page.getByRole('button', { name: 'Use', exact: true }).isEnabled();
      if (second) { await page.getByLabel('Folder path').fill(dir('nightB')); await page.getByRole('button', { name: 'Use', exact: true }).click(); }
      else both.pop();
      await Promise.all(both);
      await expect(loadedLine(page)).toHaveText(/^Loaded: /);
      await page.unroute('**/api/pick/use');
      const pageLine = await note();
      const server = await page.evaluate(async () => { const d = await (await fetch('api/loaded')).json(); return { label: d.loaded && (d.loaded.label || d.loaded.name || JSON.stringify(d.loaded).slice(0, 120)), n: (d.photos || []).length }; });
      await openPhotos(page);
      const rows = await rowNames();
      facts.race = { secondClickPossible: second, pageLine, server, rows };
      expect(pageLine, `the page line agrees with the server (${JSON.stringify(server)})`).toContain(`${server.n} photo`);
      expect(pageLine, 'the last choice (nightB) wins').toMatch(/nightB/);
      expect(String(server.label), 'GET api/loaded names nightB: the server holds the last click too').toMatch(/nightB/);
      return `second click possible while loading: ${second}; page "${pageLine}", server holds ${JSON.stringify(server)}`;
    });

    await sheet.row('D6b F5 after loads, then a load works at once (the server must not call it stale)', P, async () => {
      await page.reload();
      await expect(loadedLine(page)).toHaveText(/^Loaded: /);
      await loadFolder(page, dir('nightA'), /^Loaded: nightA · 2 photos/);
      await expect(page.locator('body')).not.toHaveClass(/loading/);
      const server = await page.evaluate(async () => (await (await fetch('api/loaded')).json()).loaded.label);
      expect(String(server)).toMatch(/nightA/);
      return `after F5 the first load answers at once: "${await loadedLine(page).innerText()}", server holds ${server}`;
    });

    await sheet.row('D7 results and F5: kept (round 2: each photo is saved as it finishes)', P, async () => {
      await loadFolder(page, dir('nightA'), /^Loaded: nightA · 2 photos/);
      await setOffset(page, '+2559d11h08m');
      await solveAndWait(page, 2);
      const solved = await page.locator('#rows tbody tr.click:not(.wait)').count();
      expect(solved).toBeGreaterThan(0);
      await page.reload();
      await expect(loadedLine(page)).toHaveText(/^Loaded: nightA · 2 photos/);
      await note();
      await expect(page.locator('#rows tbody tr.click:not(.wait)')).toHaveCount(solved);
      facts.dirtyReload = { solvedRows: solved };
      await probeState(page, 'h', 'after-dirty-reload', { widths: ['1180'] });
      return `${solved} solved rows before F5, the same after (read from the sidecars)`;
    });

    await sheet.row('D8 the status line always says what is loaded (U7, B-P7, B-P9)', P, async () => {
      for (const l of lines) expect(l).toMatch(STATUS);
      return `${lines.length} readings: ${[...new Set(lines)].join(' | ')}`;
    });
    sheet.note('NOT-APPLICABLE previous-build cache / service-worker update (I10): the page has no service worker; the server sends the page inline');
    sheet.note('SEE f row 6 and g frame 07 :: restart the server -> Previous runs');
  } finally {
    writeProbe('h'); writeJson('facts-h.json', facts);
    await w.ctx.close().catch(() => {});
    await srv.stop();
  }
  const fails = sheet.finish(w.problems);
  expect(fails).toEqual([]);
  expect(probeRows.filter((r) => r.spec === 'h' && !r.pass).map((r) => `${r.state}@${r.width}: ${r.fail}`)).toEqual([]);
  expect(w.problems, 'I6').toEqual([]);
});
