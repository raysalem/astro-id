// Gate 3: the round-1 owner sheet for standalone mode (rows 0, 1-8, 7a, 7b, 10-14), every mechanical part automated,
// kept as a regression net and moved to the round-2 rules (2026-12-05): the bare-port address and the plain badge,
// no Save (each photo is saved as it finishes), no albums (rows 5, 14, 14a retired: A01, the owner rule "astro-id is
// not an organizer"), Export is step 4, Compute offset refuses this computer's own time (T04). The current sheet is l.
// One test.step per row, named by the row id. Three server sessions on one data folder: (1) started on nightA,
// (2) restarted with no folder, (3) restarted with the library file missing. Row 9 (Facet mode) is not run here.
// The real File Explorer window (7b) cannot be driven headless: api/pick/native is answered at the network layer.
import { Page } from '@playwright/test';
import { COMMIT, Sheet, Srv, Watched, area, closeLoadBox, expect, fs, loadFolder, loadedLine, openLoadBox, openPage, openPhotos,
  openStep, path, setLocation, setOffset, startServer, test, thumbsLoaded, typePath } from './helpers/gate3';

const A = area('f');
const dir = (sub: string) => `${A.photos}/${sub}`;
const B_FRAMES = ['03-dawn-orion-sirius.jpg', '04-orion-rising.jpg', '05-dawn-jupiter-mars.jpg'];
const pad = (n: number) => String(n).padStart(2, '0');
const boxAtStart: Record<string, string> = {};   // the location box right after a load, per folder
const localStamp = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;

test('f-ray-sheet', async ({ browser }) => {
  const sheet = new Sheet('f');
  let srv: Srv = await startServer('f', [dir('nightA')]);
  let w: Watched = await openPage(browser);
  let page: Page = w.page;
  const P = () => page;
  const problems: string[] = [];
  try {
    await sheet.row('7a the address is the bare port (decision 2026-12-05)', P, async () => {
      await page.goto(srv.origin);
      await expect(page).toHaveURL(srv.origin);
      await expect(page.getByRole('heading', { name: /Astro/ })).toBeVisible();
      return `${srv.origin} stays the address; page shown`;
    });

    await sheet.row('0 header version badge', P, async () => {
      await expect(page.locator('#appVersion'), 'one plain thing to quote (decision 2026-12-05)').toHaveText(/^astro-id-/);
      const badge = (await page.locator('#appVersion').innerText()).trim();
      expect(badge, 'version id name-X.Y.Z-sha (owner 2026-12-06)').toMatch(/^astro-id-\d+\.\d+\.\d+(-[0-9a-f]{4,40}\+?)?$/);
      if (COMMIT) expect(await page.locator('#aboutBuild').textContent(), 'the commit is in Help').toContain(COMMIT);
      const b = (await page.locator('#appVersion').boundingBox())!;
      expect(b.y + b.height, 'badge inside the first screen').toBeLessThan(880);
      return `badge "${badge}"`;
    });

    await sheet.row('1 the folder loads at once', P, async () => {
      await expect(loadedLine(page)).toHaveText(/^Loaded: nightA · 2 photos/);
      const text = await page.locator('body').innerText();
      expect(text, 'no Facet wording').not.toMatch(/facet/i);
      const tips = await page.evaluate(() => [...document.querySelectorAll('[title],[placeholder],[aria-label]')]
        .filter((e) => (e as HTMLElement).offsetParent !== null)
        .map((e) => [e.getAttribute('title'), e.getAttribute('placeholder'), e.getAttribute('aria-label')].join('|')).filter((s) => /facet/i.test(s)));
      expect(tips, 'no Facet in a tooltip or placeholder').toEqual([]);
      return `"${await loadedLine(page).innerText()}", 0 "Facet" on the page`;
    });

    await sheet.row('7 load box holds only Browse, Previous runs, typed path (folded)', P, async () => {
      await openLoadBox(page);
      const parts = await page.locator('#localBox').evaluate((box) => [...box.children]
        .filter((e) => (e as HTMLElement).offsetParent !== null && e.getBoundingClientRect().height > 0)
        .map((e) => ((e as HTMLElement).innerText || '').trim().split('\n')[0]));
      expect(parts.map((p) => p.replace(/ \(\d+\)$/, ''))).toEqual(['Browse with File Explorer...', 'Previous runs', 'Type a folder path instead']);
      await expect(page.getByLabel('Folder path'), 'the typed path starts folded').toBeHidden();
      const text = await page.locator('#localBox').innerText();
      expect(text, 'no drives, no This computer, no Home').not.toMatch(/This computer|\bHome\b|\b[A-Z]:\\|Use this folder/);
      return `children in order: ${parts.join(' | ')}`;
    });

    await sheet.row('7b Browse button; Cancel changes nothing (dialog answered at the network layer)', P, async () => {
      const browse = page.getByRole('button', { name: 'Browse with File Explorer...' });
      await expect(browse).toBeVisible();
      await expect(browse).toBeEnabled();
      const before = { line: await loadedLine(page).innerText(), rows: await page.locator('#rows tbody tr').count() };
      const n0 = w.nativeCalls.length, r0 = w.requests.length;
      await browse.click();                                   // openPage answers {cancelled: true}: no real window opens
      await expect.poll(() => w.nativeCalls.length).toBe(n0 + 1);
      await expect(browse).toBeEnabled();
      await expect(page.locator('#localMsg')).toHaveText('');
      expect({ line: await loadedLine(page).innerText(), rows: await page.locator('#rows tbody tr').count() }).toEqual(before);
      expect(w.requests.slice(r0).filter((r) => /pick\/use|recent\/load/.test(r)), 'no load after Cancel').toEqual([]);
      // a chosen folder: the dialog's answer is replaced by the server's own "use this folder" for nightB
      await page.route('**/api/pick/native', async (route) => {
        const resp = await route.fetch({ url: route.request().url().replace('api/pick/native', 'api/pick/use'),
          postData: JSON.stringify({ path: dir('nightB'), load: true }) });
        await route.fulfill({ response: resp });
      });
      await browse.click();
      await expect(loadedLine(page)).toHaveText(/^Loaded: nightB · 3 photos/);
      await page.unroute('**/api/pick/native');
      await expect(browse, 'the box folds after the load').toBeHidden();
      return 'button visible and enabled; Cancel: same loaded line, same rows, no load call; a chosen folder (stubbed) loads nightB';
    });
    sheet.note('MANUAL 7b (part) :: the real Windows Select Folder window (opens, comes to the front, returns the folder) cannot be driven by a headless browser');

    await sheet.row('2 location: set a site for the folder', P, async () => {
      await setLocation(page, '32.6064, -116.3239, 1100', 'Tierra del Sol');
      await expect(page.locator('#st1')).toContainText('Tierra del Sol');
      const cfg = JSON.parse(fs.readFileSync(path.join(dir('nightB'), 'astro-id.json'), 'utf8'));
      expect(cfg.site.lat).toBeCloseTo(32.6064, 3);
      return `step 1 badge "Tierra del Sol"; nightB/astro-id.json written`;
    });

    await sheet.row('3 time offset, then plate solve; a bad clock gives the horizon hint', P, async () => {
      // first with the camera clock as recorded (2019): the hint must appear
      await openStep(page, /3\. Plate solve/);
      await page.locator('#solve').click();     // "Plate solve", then "Plate solve again"
      await expect(page.locator('#progBox'), 'progress shows').toBeVisible({ timeout: 20_000 });
      await expect(page.locator('#solveinfo')).toContainText(/Done: \d of 3 solved/, { timeout: 420_000 });
      const hint = page.getByText(/sky was below the horizon/);
      const hintShownAlone = await hint.first().isVisible().catch(() => false);
      const st2 = await page.locator('#st2').innerText();
      await openStep(page, /2\. Time/);
      await expect(hint.first(), 'the horizon hint (in 2. Time)').toBeVisible();
      const hb = (await hint.first().boundingBox())!;
      // then with the right offset
      await setOffset(page, '+2559d11h08m');
      await openStep(page, /3\. Plate solve/);
      await page.locator('#solve').click();     // "Plate solve", then "Plate solve again"
      await expect(page.locator('#progBox')).toBeVisible({ timeout: 20_000 });
      await expect(page.locator('#solveNow')).toContainText(/Solving \d of 3/);
      await expect(page.locator('#solveinfo')).toContainText('Done: 3 of 3 solved', { timeout: 420_000 });
      await expect(page.locator('#rows tbody tr.click:not(.wait)')).toHaveCount(3);
      await expect(page.locator('#rows')).toContainText(/orion/i);
      await expect(hint, 'no hint with the right clock').toHaveCount(0);
      return `bad clock: hint present; visible without opening 2. Time: ${hintShownAlone} (step 2 badge then: "${st2}", hint y=${Math.round(hb.y)}); right offset: ${await page.locator('#solveinfo').textContent()}`;
    });

    await sheet.row('4 saved as each photo finishes: files beside the photos in the copy (round 2, no Save)', P, async () => {
      for (const f of B_FRAMES) expect(fs.existsSync(path.join(dir('nightB'), f + '.astro-id.json')), f + '.astro-id.json').toBe(true);
      await expect(page.locator('#s4').getByRole('button', { name: /^Save/ }).filter({ visible: true })).toHaveCount(0);
      return '3 files written beside the photos during the solve; no Save button';
    });

    sheet.note('RETIRED 5, 14, 14a :: albums are gone from standalone (A01; owner 2026-12-05: astro-id is not an organizer, one folder at a time)');

    await sheet.row('10 top folder: own photos only, no location; subfolder: its own saved site', P, async () => {
      await loadFolder(page, dir('top'), /^Loaded: top · 2 photos/);
      await expect(page.locator('#st1')).toHaveText(/no GPS in these 2 photos: set the location below/);   // owner 2026-12-05 words for a folder with no site and no GPS
      const topInfo = await page.locator('#folderinfo').innerText();
      expect(topInfo, 'the subfolder is named, not loaded (H01, H02)').toMatch(/astro/);
      await loadFolder(page, dir('top/astro'), /^Loaded: astro · 2 photos/);
      await expect(page.locator('#st1')).not.toHaveText(/no GPS in these/);
      return `top: 2 photos, badge "no GPS in these 2 photos", line "${topInfo.split('\n')[0]}"; astro: its own site "${await page.locator('#st1').innerText()}"`;
    });

    await sheet.row('11 phone folder: location offered from photo GPS, nothing saved until Save location', P, async () => {
      await loadFolder(page, dir('phone'), /^Loaded: phone · 3 photos/);
      await openStep(page, /1\. Location/);
      const gps = page.getByRole('button', { name: /^Use the photos' own GPS/ });
      await expect(gps).toHaveText(/^Use the photos' own GPS: 32\.6140?, -116\.3330? \(3 photos\)$/);
      const label = await gps.innerText();
      boxAtStart.phone = await page.locator('#locText').inputValue();   // judged in row 12a
      await gps.click();
      await expect(page.locator('#locText')).toHaveValue(/^32\.614\d*, -116\.333/);
      await expect(page.locator('#locSummary')).toBeVisible();
      const sum = await page.locator('#locSummary').innerText();
      expect(fs.existsSync(path.join(dir('phone'), 'astro-id.json')), 'nothing saved before Save location').toBe(false);
      return `"${label}"; click fills the box and previews: "${sum}"; no astro-id.json yet`;
    });

    await sheet.row('12 saved locations: listed in another folder, one click fills and previews, x removes', P, async () => {
      await page.getByLabel('Site name').fill('Phone spot');
      await page.getByRole('button', { name: 'Save location', exact: true }).click();
      await expect(page.locator('#locMsg')).toContainText('located');
      expect(fs.existsSync(path.join(dir('phone'), 'astro-id.json')), 'saved now').toBe(true);
      await loadFolder(page, dir('nightC'), /^Loaded: nightC · 1 photo/);
      await openStep(page, /1\. Location/);
      const list = page.locator('#siteList');
      await expect(list).toContainText('Saved locations:');
      boxAtStart.nightC = await page.locator('#locText').inputValue();   // judged in row 12a
      await list.getByRole('button', { name: 'Phone spot', exact: true }).click();
      await expect(page.locator('#locText')).toHaveValue(/^32\.614/);
      await expect(page.locator('#locSummary')).toContainText('will get this location');
      await page.getByRole('button', { name: 'Cancel', exact: true }).click();
      const names = await list.innerText();
      await list.getByRole('button', { name: 'Remove Phone spot' }).click();
      await expect(list).not.toContainText('Phone spot');
      return `list "${names.replace(/\s+/g, ' ')}"; click filled the box + preview; x removed "Phone spot"`;
    });

    await sheet.row('12a the location box starts empty in a folder with no site of its own (no text carried over)', P, async () => {
      expect(boxAtStart, 'phone was loaded after a folder with a saved site; nightC after phone').toEqual({ phone: '', nightC: '' });
      return 'empty in both';
    });

    await sheet.row('13 time: empty offset, Compute offset from the camera clock', P, async () => {
      await openStep(page, /2\. Time/);
      const off = page.getByLabel('Offset');
      await expect(off).toHaveValue('');
      await expect(off).toHaveAttribute('placeholder', '0');
      const cam = page.getByLabel('Camera clock now');
      await cam.fill(localStamp(new Date()));
      await page.getByRole('button', { name: 'Compute offset' }).click();
      await expect(page.getByText("that is this computer's time"), 'T04: the computer time is refused, not taken as a right clock').toBeVisible();
      await expect(off).toHaveValue('');
      const right = 'refused (T04)';
      await cam.fill(localStamp(new Date(Date.now() - ((2 * 24 + 3) * 60 + 5) * 60_000)));
      await page.getByRole('button', { name: 'Compute offset' }).click();
      await expect(off).toHaveValue(/^\+2d0?3h0[56]m$/);
      return `this computer's time -> ${right}; a clock 2 d 3 h 5 min behind -> "${await off.inputValue()}"`;
    });



    // ---- session 2: stop the server, start it again with no folder
    await page.goto('about:blank');
    problems.push(...w.problems);
    await w.ctx.close(); await srv.stop();
    srv = await startServer('f', []);
    w = await openPage(browser); page = w.page;
    await sheet.row('6 restart with no folder: Previous runs, Open, saved labels back', P, async () => {
      await page.goto(srv.url);
      await expect(loadedLine(page)).toHaveText('Nothing loaded yet.');
      await expect(page.locator('#recentBox')).toContainText('Previous runs');
      const row = page.locator('#recentList .li').filter({ hasText: /› nightB/ }).first();
      const rowText = (await row.innerText()).replace(/\s+/g, ' ');
      await row.getByRole('button', { name: 'Open' }).click();
      await expect(loadedLine(page)).toHaveText(/^Loaded: nightB · 3 photos/);
      await expect(page.locator('#rows tbody tr.click:not(.wait)')).toHaveCount(3);
      await openStep(page, /4\. Export/);
      await expect(page.getByRole('button', { name: 'Export 3 labeled copies' })).toBeEnabled();
      return `Previous runs row "${rowText}"; Open -> nightB 3 photos, 3 saved rows, Export 3 labeled copies offered`;
    });

    // ---- session 3: the library file is missing (as after renaming local-library.sqlite)
    await page.goto('about:blank');
    problems.push(...w.problems);
    await w.ctx.close(); await srv.stop();
    fs.mkdirSync(path.join(A.data, 'renamed-away'), { recursive: true });
    srv = await startServer('f', [], { db: path.join(A.data, 'renamed-away', 'local-library.sqlite') });
    w = await openPage(browser); page = w.page;
    await sheet.row('8 library file missing: labels still show from the files beside the photos; Previous runs empty', P, async () => {
      await page.goto(srv.url);
      await expect(loadedLine(page)).toHaveText('Nothing loaded yet.');
      await expect(page.getByRole('button', { name: 'Browse with File Explorer...' })).toBeVisible();
      await expect(page.locator('#recentBox'), 'Previous runs empty').toBeHidden();
      await loadFolder(page, dir('nightB'), /^Loaded: nightB · 3 photos/);
      await expect(page.locator('#rows tbody tr.click:not(.wait)')).toHaveCount(3);
      await openStep(page, /4\. Export/);
      await expect(page.getByRole('button', { name: 'Export 3 labeled copies' })).toBeEnabled();
      return 'no Previous runs; nightB: 3 saved rows from the sidecars, export offered';
    });
    sheet.note('NOT-RUN 9 :: Facet mode: left for the Facet session (no Facet server is started or called by this gate)');
    await closeLoadBox(page);
  } finally {
    problems.push(...w.problems);
    await w.ctx.close().catch(() => {});
    await srv.stop();
  }
  const fails = sheet.finish(problems);
  expect(fails).toEqual([]);
  expect(problems.filter((p) => !/HTTP 4\d\d/.test(p)), 'no console error, page error or 5xx (I6)').toEqual([]);
});
