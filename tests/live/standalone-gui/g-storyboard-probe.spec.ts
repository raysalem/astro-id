// Gate 3: the brief's storyboard (frames 01 to 07) with ui-probe at every key state and every test view
// (1180x880, 1480x1100, 2950x1100, 390x844, dark), the design census, flow metrics for frames 2 to 6, and the
// three cards of the human-review page. Fresh data folder; the server is restarted once for frame 07.
import type { Page } from '@playwright/test';
import { captureForHuman } from './helpers/human-review-reporter';
import { blankAreaRatio, installFlowMetrics, measureClick } from './helpers/ui-probe.helpers';
import { EXTRA, WIDTHS, area, expect, fs, loadedLine, openPage, openStep, path, probeRows, probeState, setView, startServer,
  test, typePath, writeJson, writeProbe } from './helpers/gate3';

const A = area('g');
const dir = (sub: string) => `${A.photos}/${sub}`;

/** Narrow frames (Facet desktop side panel 379 px; phone frames 287 to 311; phones 360 to 420): no table may run past its step card. */
async function tablesFit(page: Page, state: string, problems: string[]) {
  for (const w of [287, 299, 311, 340, 341, 360, 379, 390, 420]) {
    await setView(page, { w, h: 844, dark: false });
    const bad = await page.evaluate(() => [...document.querySelectorAll('details[open] table')].map((t) => {
      const card = t.closest('details')!.getBoundingClientRect(), r = t.getBoundingClientRect();
      return { id: t.id, over: Math.round(r.right - card.right), shown: r.width > 0 };
    }).filter((x) => x.shown && x.over > 0));
    const sx = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    if (bad.length || sx > 0) problems.push(`${state} at ${w}: ${JSON.stringify(bad)} page sideways ${sx}px`);
  }
}

test('g-storyboard-probe', async ({ browser }) => {
  let srv = await startServer('g', []);
  let w = await openPage(browser);
  let page = w.page;
  const facts: Record<string, unknown> = {};
  const flow: any[] = [];
  const problems: string[] = [];
  const narrow: string[] = [];
  let lastCls = 0;
  const cls = async () => page.evaluate(() => (window as any).__cls ?? 0);
  const inView = async (sel: string) => page.locator(sel).first().evaluate((e) => {
    const r = e.getBoundingClientRect();
    return { shown: (e as HTMLElement).offsetParent !== null && r.height > 0, top: Math.round(r.top), bottom: Math.round(r.bottom),
      inside: r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth && r.height > 0 };
  }).catch(() => null);
  const frame = async (name: string, target: string | null, wait: () => Promise<unknown>) => {
    const ackMs = target ? await measureClick(page, target) : null;
    await wait();
    const now = await cls();
    flow.push({ frame: name, click: target, ackMs: ackMs == null ? null : Math.round(ackMs), clsDelta: +(now - lastCls).toFixed(4), clsTotal: +now.toFixed(4),
      blankRatio: +(await blankAreaRatio(page)).toFixed(2) });
    lastCls = now;
  };
  try {
    await installFlowMetrics(page);
    await page.addInitScript(() => { (window as any).__clicks = 0; addEventListener('click', (e) => { if (e.isTrusted) (window as any).__clicks++; }, true); });

    await test.step('01 entry (empty): nothing loads by itself', async () => {
      await page.goto(srv.url);
      await expect(loadedLine(page)).toHaveText('Nothing loaded yet.');
      await expect(page.getByRole('button', { name: 'Browse with File Explorer...' })).toBeVisible();
      facts.badge = (await page.locator('#appVersion').innerText()).trim();
      facts.requestsOnOpen = [...new Set(w.requests)];
      expect(w.requests.filter((r) => /pick|recent\/load|thumb|solve|photos/.test(r)), 'U11: no load on open').toEqual([]);
      facts.emptyStateText = (await page.locator('main').innerText()).split('\n').map((l) => l.trim()).filter(Boolean).slice(0, 12);
      await probeState(page, 'g', 'empty', { shot: '01-entry', variants: true });
      await captureForHuman(page, 'load-box-1180', 'First open, nothing loaded: is it clear what to do first, and is the load box calm enough?', { url: srv.origin });
    });

    await test.step('error in view: a typed path that does not exist', async () => {
      await typePath(page, dir('no-such-night'));
      await page.getByRole('button', { name: 'Use', exact: true }).click();
      const msg = page.locator('#typedMsg');
      await expect(msg).not.toHaveText(/^(loading\.\.\.)?$/);
      facts.errorText = await msg.innerText();
      expect(facts.errorText as string, 'plain words').not.toMatch(/Traceback|Errno|\{"|HTTP Error/);
      const perWidth: Record<string, unknown> = {};
      for (const v of WIDTHS) {     // I7 / U14 by geometry: the message box is inside the viewport and near the field
        await setView(page, v);
        const m = (await inView('#typedMsg'))!, f = (await inView('#typedPath'))!;
        perWidth[v.n] = { msg: m, field: f, gapPx: f.top - m.bottom };
        expect(m.inside, `error inside the viewport at ${v.n}`).toBe(true);
      }
      facts.errorGeometry = perWidth;
      await probeState(page, 'g', 'error', { shot: 'x1-error-bad-path', variants: true, dir: EXTRA });
    });

    await test.step('02 loaded', async () => {
      await page.getByLabel('Folder path').fill(dir('nightB'));
      await frame('02-loaded', '#typedGo', () => expect(loadedLine(page)).toHaveText(/^Loaded: nightB · 3 photos/));
      facts.loaded = { line: await loadedLine(page).innerText(), setupLine: await page.locator('#folderinfo').innerText(),
        openSteps: await page.locator('details.step[open] > summary').allInnerTexts(),
        solveSummaryInView: await inView('#s3 > summary'), resultsSummaryInView: await inView('#s4 > summary'),
        loadBoxHidden: await page.locator('#localBox').isHidden() };
      await probeState(page, 'g', 'loaded', { shot: '02-loaded', variants: true });
    });

    await test.step('03 location set', async () => {
      await page.locator('#locText').fill('32.6064, -116.3239, 1100');
      await page.getByRole('button', { name: 'Preview', exact: true }).click();
      await expect(page.locator('#locSummary')).toContainText('3 of 3 photo(s) will get this location');
      await page.getByLabel('Site name').fill('Tierra del Sol');
      await frame('03-location-set', '#locApply', () => expect(page.locator('#st1')).toContainText('Tierra del Sol'));
      facts.locationSet = { setupLine: (await page.locator('#folderinfo').innerText()), badge: await page.locator('#st1').innerText(),
        step1Open: await page.locator('#s1').evaluate((d) => (d as HTMLDetailsElement).open),
        openSteps: await page.locator('details.step[open] > summary').allInnerTexts(), locMsgInView: await inView('#locMsg') };
      await probeState(page, 'g', 'location-set', { shot: '03-location-set' });
    });

    await test.step('04 solving (busy)', async () => {
      await openStep(page, /2\. Time/);
      await page.getByLabel('Offset').fill('+2559d11h08m');
      await page.getByLabel('Offset').press('Tab');
      await expect(page.locator('#st2')).toContainText('+2559d11h08m');
      await openStep(page, /3\. Plate solve/);
      await frame('04-solving', '#solve', () => expect(page.locator('#progBox')).toBeVisible({ timeout: 20_000 }));
      const blanks: number[] = [];
      for (let i = 0; i < 3; i++) blanks.push(+(await blankAreaRatio(page)).toFixed(2));
      facts.busy = { counter: await page.locator('#solveNow').innerText(), badge: await page.locator('#st3').innerText(),
        solveButtonDisabled: await page.locator('#solve').isDisabled(), stopControls: await page.getByRole('button', { name: /stop|cancel solve/i }).count(),
        skeletonRows: await page.locator('[class*=skeleton], [aria-busy=true]').count(), resultsRowsWhileBusy: await page.locator('#rows tbody tr.click:not(.wait)').count(),
        blankRatios: blanks, progressInView: await inView('#progBox') };
      await probeState(page, 'g', 'busy', { shot: '04-solving' });
      facts.busyStillRunningAfterProbe = await page.locator('#progBox').isVisible();
    });

    await test.step('05 results', async () => {
      await expect(page.locator('#solveinfo')).toContainText('Done: 3 of 3 solved', { timeout: 420_000 });
      // round 2: each photo is saved as it finishes; the rows of step 3 are the results
      await frame('05-results', null, () => expect(page.locator('#rows tbody tr.click:not(.wait)')).toHaveCount(3));
      facts.results = { badge: await page.locator('#st3').innerText(), info: await page.locator('#solveinfo').innerText(),
        firstRowInView: await inView('#rows tbody tr'), savedWord: /saved/.test(await page.locator('#rows').innerText()) };
      await probeState(page, 'g', 'results', { shot: '05-results', variants: true });
      await captureForHuman(page, 'results-1180', 'Results after a plate solve (1180 wide): can you read what each photo caught, and that each is saved?', { url: srv.origin });
      await setView(page, WIDTHS[3]);
      await captureForHuman(page, 'results-phone-390', 'The same results at phone width: same order, nothing lost, still usable?', { url: srv.origin, fullPage: true });
      await tablesFit(page, 'results', narrow);
      await setView(page, WIDTHS[0]);
    });

    await test.step('06 viewer (round 2: replaces Save)', async () => {
      await frame('06-saved', '#rows tbody tr.click', () => expect(page.locator('#vSvg text').first()).toBeVisible({ timeout: 30_000 }));
      facts.saved = { viewerPos: await page.locator('#vPos').innerText(), labels: await page.locator('#vSvg text').count() };
      await page.keyboard.press('Escape');
      await expect(page.locator('#sv')).toBeHidden();
      facts.saved.undo = await page.locator('#undoBtn').innerText().catch(() => '');
      facts.clicksMainTask = await page.evaluate(() => (window as any).__clicks);
      await probeState(page, 'g', 'saved', { shot: '06-saved' });
      await tablesFit(page, 'saved', narrow);
      await page.evaluate(() => document.querySelectorAll('details').forEach((d) => { (d as HTMLDetailsElement).open = true; }));
      await tablesFit(page, 'saved, every step open (Culling and its Rule too)', narrow);
      await page.evaluate(() => document.querySelectorAll('details').forEach((d) => { (d as HTMLDetailsElement).open = false; }));
      await setView(page, WIDTHS[0]);
    });

    await test.step('07 reopen: server restarted, Previous runs, Load again', async () => {
      await page.goto('about:blank');
      problems.push(...w.problems);
      await w.ctx.close(); await srv.stop();
      srv = await startServer('g', []);
      w = await openPage(browser); page = w.page;
      await page.goto(srv.url);
      await expect(loadedLine(page)).toHaveText('Nothing loaded yet.');
      const row = page.locator('#recentList .li').filter({ hasText: 'nightB' }).first();
      await expect(row.getByRole('button', { name: 'Open' })).toBeVisible();
      facts.reopen = { row: (await row.innerText()).replace(/\s+/g, ' ') };
      await probeState(page, 'g', 'reopen', { shot: '07-reopen' });
      await row.getByRole('button', { name: 'Open' }).click();
      await expect(loadedLine(page)).toHaveText(/^Loaded: nightB · 3 photos/);
      await expect(page.locator('#rows tbody tr.click:not(.wait)')).toHaveCount(3);          // labels back from the sidecars
      await probeState(page, 'g', 'reopen-loaded', { shot: 'x2-reopen-loaded', dir: EXTRA });
    });
  } finally {
    problems.push(...w.problems);
    facts.problems = problems;
    writeProbe('g'); writeJson('flow-metrics.json', flow); writeJson('facts-g.json', facts);
    await w.ctx.close().catch(() => {});
    await srv.stop();
  }
  console.log('FLOW ' + JSON.stringify(flow));
  const failed = probeRows.filter((r) => r.spec === 'g' && !r.pass).map((r) => `${r.state}@${r.width}: ${r.fail}`);
  // D8 by geometry: at 2950 the content column keeps its max width and sits in the middle
  for (const r of probeRows.filter((x) => x.spec === 'g' && x.width === '2950')) {
    expect(r.geo.main.width, `D8 ${r.state}: content column width at 2950`).toBeLessThanOrEqual(1100);
    expect(Math.abs((r.geo.main.left + r.geo.main.right) / 2 - 1475), `D8 ${r.state}: column centred`).toBeLessThanOrEqual(8);
  }
  // D8: the header (title, version, Help) lines up with the content column, not with the window edges
  const wide = probeRows.find((x) => x.spec === 'g' && x.width === '2950' && x.state === 'results');
  if (wide) expect.soft(wide.geo.help.right - wide.geo.main.right, 'D8: Help button right edge vs the content column right edge at 2950 (px)').toBeLessThanOrEqual(16);
  // F4: layout shift per frame under 0.05
  expect.soft(flow.filter((f) => f.clsDelta >= 0.05).map((f) => `${f.frame}: CLS ${f.clsDelta}`), 'F4: layout shift').toEqual([]);
  expect.soft(flow.filter((f) => f.ackMs != null && f.ackMs > 150).map((f) => `${f.frame}: ${f.ackMs} ms`), 'F5: click to first change').toEqual([]);
  expect.soft(failed, 'ui-probe invariants (I1-I7) at every state and view').toEqual([]);
  // allowed: the 404 of the typed path that does not exist (the error step), and Chrome's own console line for it
  writeJson('narrow-g.json', narrow);
  expect.soft(narrow, 'I3: every open table fits its step card at 287 to 420 px (Facet side panel, phones)').toEqual([]);
  expect.soft(problems.filter((p) => !/HTTP 404 POST api\/pick\/use|status of 404/.test(p)), 'I6: no console error, page error, 5xx or unexpected 4xx').toEqual([]);
});
