// Shared helpers of the gate specs (f to i). Everything comes from the work folder that gate3.py prepares
// (env ASTRO_GATE3_ROOT): one area per spec with photos/ (copies of the example frames) and data/ (its own databases).
// The specs start their own servers, so a restart is a step inside a spec.
import { Browser, BrowserContext, Page, expect, test } from '@playwright/test';
import { ChildProcess, execSync, spawn } from 'node:child_process';
import * as fs from 'node:fs';
import * as net from 'node:net';
import * as path from 'node:path';
import { expectCleanUI } from './ui-probe.helpers';

export const ROOT = path.resolve(process.env.ASTRO_GATE3_ROOT || path.join(__dirname, '..', 'work'));
export const OUT = path.resolve(process.env.ASTRO_GATE3_OUT || path.join(ROOT, 'out'));
export const SHOTS = path.join(OUT, 'shots');
export const EXTRA = path.join(SHOTS, 'extra');
const REPO = path.resolve(process.env.ASTRO_GATE3_REPO || path.join(__dirname, '..', '..', '..', '..'));
const PY = process.env.ASTRO_GATE3_PY || 'python';
export const COMMIT = process.env.ASTRO_GATE3_COMMIT || '';
fs.mkdirSync(EXTRA, { recursive: true });

export const fwd = (p: string) => p.split(path.sep).join('/');
export function area(name: string) {
  const dir = path.join(ROOT, name);
  return { dir, photos: fwd(path.join(dir, 'photos')), data: path.join(dir, 'data') };
}

const FACET_ENV = ['FACET_URL', 'FACET_TOKEN', 'FACET_EDITION_PASSWORD', 'FACET_USERNAME', 'FACET_PASSWORD',
  'FACET_ADDON_ID', 'FACET_LAUNCH_SECRET', 'FACET_PORT'];

function freePort(): Promise<number> {
  return new Promise((res, rej) => {
    const s = net.createServer();
    s.once('error', rej);
    s.listen(0, '127.0.0.1', () => { const p = (s.address() as net.AddressInfo).port; s.close(() => res(p)); });
  });
}

export interface Srv { url: string; origin: string; port: number; proc: ChildProcess; stop: () => Promise<void>; }

/** Starts `astro-id serve --source local` on a free port. `db` = the library file (default data/local-library.sqlite). */
export async function startServer(areaName: string, folders: string[] = [], o: { db?: string; port?: number; data?: string } = {}): Promise<Srv> {
  const a = area(areaName);
  const env: Record<string, string> = {};
  for (const [k, v] of Object.entries(process.env)) if (v !== undefined && !FACET_ENV.includes(k)) env[k] = v;
  Object.assign(env, { PYTHONPATH: REPO, PYTHONUNBUFFERED: '1',
    // isolation: every state file in this area's data folder, never the user's %LOCALAPPDATA%stro-id
    ASTRO_ID_LOCAL_DB: o.db || path.join(o.data || a.data, 'local-library.sqlite'),
    ASTRO_ID_LOCAL_LEDGER: path.join(o.data || a.data, 'local-ledger.sqlite'),
    ASTRO_ID_LEDGER: path.join(o.data || a.data, 'ledger.sqlite') });
  const port = o.port || await freePort();   // a restart keeps its port: the same address, as the user has it
  const proc = spawn(PY, ['-c', 'import sys; from astro_id.cli import main; sys.exit(main())', 'serve', '--source', 'local',
    '--no-browser', '--port', String(port), ...folders], { cwd: REPO, env, stdio: ['ignore', 'pipe', 'pipe'] });
  const log = fs.createWriteStream(path.join(a.dir, 'server.log'), { flags: 'a' });
  const url = await new Promise<string>((res, rej) => {
    let buf = '';
    const t = setTimeout(() => rej(new Error('the server did not start: ' + buf.slice(-400))), 60_000);
    const on = (d: Buffer) => {
      log.write(d); buf += d.toString();
      const m = /astro-id session UI: (\S+)/.exec(buf);
      if (m) { clearTimeout(t); res(m[1]); }
    };
    proc.stdout!.on('data', on); proc.stderr!.on('data', on);
    proc.once('exit', (c) => { clearTimeout(t); rej(new Error(`the server exited (${c}): ${buf.slice(-400)}`)); });
  });
  const stop = async () => {
    if (proc.exitCode !== null) return;
    const gone = new Promise((r) => proc.once('exit', r));
    try { execSync(`taskkill /PID ${proc.pid} /T /F`, { stdio: 'ignore' }); } catch { proc.kill(); }
    await Promise.race([gone, new Promise((r) => setTimeout(r, 8000))]);
  };
  return { url, origin: `http://127.0.0.1:${port}/`, port, proc, stop };
}

export interface Watched { page: Page; ctx: BrowserContext; problems: string[]; nativeCalls: number[]; requests: string[]; }

/** A new context + page. Guards: `api/pick/native` never reaches the server (it would open a real Windows folder
 *  window on this desktop): it is answered here as "cancelled" unless a test routes it itself. Collects console
 *  errors, page errors and HTTP >= 400 (I6) and every api request path. */
export async function openPage(browser: Browser, o: { width?: number; height?: number; video?: string; dark?: boolean } = {}): Promise<Watched> {
  const size = { width: o.width ?? 1180, height: o.height ?? 880 };
  const ctx = await browser.newContext({ viewport: size, colorScheme: o.dark ? 'dark' : 'light',
    ...(o.video ? { recordVideo: { dir: o.video, size } } : {}) });
  const page = await ctx.newPage();
  const problems: string[] = [], nativeCalls: number[] = [], requests: string[] = [];
  await ctx.route('**/api/pick/native', async (route) => {
    nativeCalls.push(Date.now());
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ cancelled: true }) });
  });
  page.on('console', (m) => { if (m.type() === 'error') problems.push(`console.error: ${m.text()}`); });
  page.on('pageerror', (e) => problems.push(`pageerror: ${e.message}`));
  page.on('response', (r) => { if (r.status() >= 400) problems.push(`HTTP ${r.status()} ${r.request().method()} ${r.url().replace(/^https?:\/\/[^/]+\//, '')   /* the address is the bare port (2026-12-05) */}`); });
  page.on('request', (r) => { const m = /\/(api\/[^?]*)/.exec(r.url()); if (m) requests.push(`${r.method()} ${m[1]}`); });
  return { page, ctx, problems, nativeCalls, requests };
}

// ---------------------------------------------------------------- panel actions (role / label first, ids for the rest)
export const loadedLine = (page: Page) => page.locator('#stLoadedText');
export async function openLoadBox(page: Page) {
  const browse = page.getByRole('button', { name: 'Browse with File Explorer...' });
  const change = page.getByRole('button', { name: 'Change', exact: true });
  await expect(browse.or(change).first()).toBeVisible();         // web-first: wait for the page to settle on one
  if (!(await browse.isVisible())) await change.click();
  await expect(browse).toBeVisible();
}
export async function closeLoadBox(page: Page) {
  const close = page.getByRole('button', { name: 'Close', exact: true });
  if (await close.isVisible()) await close.click();
}
export async function typePath(page: Page, folder: string) {
  await openLoadBox(page);
  const input = page.getByLabel('Folder path');
  if (!(await input.isVisible())) await page.locator('summary', { hasText: 'Type a folder path instead' }).click();
  await input.fill(folder);
}
export async function loadFolder(page: Page, folder: string, expectLine: RegExp) {
  await typePath(page, folder);
  await page.getByRole('button', { name: 'Use', exact: true }).click();
  await expect(loadedLine(page)).toHaveText(expectLine);
}
export const step = (page: Page, title: RegExp) => page.locator('details').filter({ has: page.locator('> summary', { hasText: title }) }).first();
export async function openStep(page: Page, title: RegExp) {
  const d = step(page, title);
  if (!(await d.evaluate((e) => (e as HTMLDetailsElement).open))) await d.locator('> summary').click();
}
export async function openPhotos(page: Page) {
  const d = page.locator('#photosBox');
  if (!(await d.isVisible())) return;        // standalone round 2: no photo list; the rows of step 3 are the list
  if (!(await d.evaluate((e) => (e as HTMLDetailsElement).open))) await d.locator('> summary').click();
}
export async function setLocation(page: Page, text: string, name: string) {
  await openStep(page, /1\. Location/);
  await page.locator('#locText').fill(text);
  await page.getByRole('button', { name: 'Preview', exact: true }).click();
  await expect(page.locator('#locSummary')).toContainText('will get this location');
  await page.getByLabel('Site name').fill(name);
  await page.getByRole('button', { name: 'Save location', exact: true }).click();
  await expect(page.locator('#locMsg')).toContainText('located');
}
export async function setOffset(page: Page, offset: string) {
  await openStep(page, /2\. Time/);
  await page.getByLabel('Offset').fill(offset);
  await page.getByLabel('Offset').press('Tab');
}
export async function solveAndWait(page: Page, n: number) {
  await openStep(page, /3\. Plate solve/);
  await page.getByRole('button', { name: 'Plate solve', exact: true }).click();
  await expect(page.locator('#solveinfo')).toContainText(new RegExp(`Done: \\d+ of ${n} solved`), { timeout: 420_000 });
}
export const thumbsLoaded = (page: Page, table: string) => page.locator(`${table} tbody img`).evaluateAll(
  (imgs) => imgs.filter((i) => (i as HTMLImageElement).complete && (i as HTMLImageElement).naturalWidth > 0).length);

// ---------------------------------------------------------------- ui-probe at every width
export const WIDTHS = [
  { n: '1180', w: 1180, h: 880, dark: false }, { n: '1480', w: 1480, h: 1100, dark: false },
  { n: '2950', w: 2950, h: 1100, dark: false }, { n: '390', w: 390, h: 844, dark: false },
  { n: 'dark', w: 1180, h: 880, dark: true }];
export interface ProbeRow { spec: string; state: string; width: string; pass: boolean; fail: string; census: any; geo: any; }
export const probeRows: ProbeRow[] = [];

async function settle(page: Page) { await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(null))))); }
export async function setView(page: Page, v: { w: number; h: number; dark: boolean }) {
  await page.setViewportSize({ width: v.w, height: v.h });
  await page.emulateMedia({ colorScheme: v.dark ? 'dark' : 'light' });
  await settle(page);
}

/** expectCleanUI (design:false) at the five test views; never throws: every result lands in probeRows, and the spec
 *  asserts the list at its end. `shots` = file stem: saves <stem>.png (1180) and, with variants, -1480/-2950/-390/-dark.
 *  `widths` limits the views (a busy state does not last for five). */
export async function probeState(page: Page, spec: string, state: string,
  o: { shot?: string; variants?: boolean; dir?: string; widths?: string[] } = {}) {
  const dir = o.dir || SHOTS;
  for (const v of WIDTHS) {
    if (o.widths && !o.widths.includes(v.n)) continue;
    await setView(page, v);
    let fail = '';
    try { await expectCleanUI(page, { label: `${state}-${v.n}`, design: false }); }
    catch (e: any) { fail = String(e && e.message || e).replace(/\u001b\[[0-9;]*m/g, '').split('\n')[0].slice(0, 900); }
    const r: any = await page.evaluate(() => (window as any).uiProbe({ maxFloat: 640 }));
    // geometry: the content column and the header (D8 at 2950: nothing edge to edge), result of the last action in view
    const geo = await page.evaluate(() => {
      const box = (s: string) => { const e = document.querySelector(s) as HTMLElement | null; if (!e || e.offsetParent === null && s !== 'main') return null;
        const b = e.getBoundingClientRect(); return { left: Math.round(b.left), right: Math.round(b.right), width: Math.round(b.width), top: Math.round(b.top), bottom: Math.round(b.bottom) }; };
      const longest = Math.max(0, ...[...document.querySelectorAll('main p, main div, main span, header div')]
        .filter((e) => (e as HTMLElement).offsetParent !== null && !e.children.length && (e.textContent || '').trim().length > 40)
        .map((e) => Math.round(e.getBoundingClientRect().width)));
      // the brief's "never say" words, in what is on screen now (data for the wording check; common words left out)
      const never = /\bfacet\b|sidecar|localstore|payload|\blibrary\b|\bledger\b|\bcollection\b|\brecent\b|\bhistory\b|write-back|\bskew\b|\bdelta\b|gps fix|\bobserver\b|loaded set/i;
      const wording = [...new Set((document.body.innerText || '').split('\n').map((l) => l.trim()).filter((l) => never.test(l)).map((l) => l.slice(0, 140)))];
      return { vw: innerWidth, vh: innerHeight, pageH: document.documentElement.scrollHeight, main: box('main'), header: box('header'),
        help: box('#helpBtn'), version: box('#appVersion'), widestTextLine: longest, wording };
    });
    const off = r.style.offScaleSpacing || {};
    probeRows.push({ spec, state, width: v.n, pass: !fail, fail, geo, census: {
      D1_offScaleValues: Object.keys(off).length, D1_offScaleUses: Object.values(off).reduce((s: number, x: any) => s + x.count, 0), D1_values: off,
      D2_fontSizes: r.style.fontSizes, D3_fontWeights: r.style.fontWeights, D6_filledPrimary: r.style.filledPrimaryButtons,
      D11_rawTechTerms: r.rawTechTerms, D12_truncated: r.truncated, scrollers: r.scrollers, horizontalOverflow: r.horizontalOverflow,
      offscreenAlerts: r.offscreenAlerts, wideFloating: r.wideFloating, hiddenButVisible: r.hiddenButVisible, rawI18nKeys: r.rawI18nKeys } });
    if (o.shot && (v.n === '1180' || o.variants)) {
      await page.screenshot({ path: path.join(dir, `${o.shot}${v.n === '1180' ? '' : '-' + v.n}.png`) });
      if (v.n === '1180' || v.n === '390') await page.screenshot({ path: path.join(EXTRA, `${o.shot}-${v.n}-full.png`), fullPage: true });
    }
  }
  await setView(page, WIDTHS[0]);
}
export function writeProbe(spec: string) {
  const file = path.join(OUT, 'probe-results.json');
  let all: ProbeRow[] = [];
  try { all = JSON.parse(fs.readFileSync(file, 'utf8')); } catch { /* first spec */ }
  all = all.filter((r) => r.spec !== spec).concat(probeRows.filter((r) => r.spec === spec));
  fs.writeFileSync(file, JSON.stringify(all, null, 1));
}
export function writeJson(name: string, data: unknown) { fs.writeFileSync(path.join(OUT, name), JSON.stringify(data, null, 1)); }

// ---------------------------------------------------------------- row results (one line per sheet row)
export class Sheet {
  lines: string[] = [];
  constructor(public tag: string) {}
  /** Runs one row as a test.step; a failure is recorded (with a screenshot) and the next row still runs. */
  async row(id: string, page: () => Page, fn: () => Promise<string | void>) {
    try {
      const ev = await test.step(id, fn);
      this.lines.push(`AUTOMATED-PASS ${id}${ev ? ' :: ' + ev : ''}`);
    } catch (e: any) {
      const msg = String(e && e.message || e).replace(/\u001b\[[0-9;]*m/g, '').split('\n').slice(0, 12).join('\n      ');
      const shot = path.join(EXTRA, `FAIL-${this.tag}-${id.replace(/[^\w.-]+/g, '_').slice(0, 40)}.png`);
      await page().screenshot({ path: shot, fullPage: true }).catch(() => {});
      this.lines.push(`AUTOMATED-FAIL ${id}\n      ${msg}\n      screenshot: ${shot}`);
    }
  }
  note(line: string) { this.lines.push(line); }
  finish(problems: string[]) {
    const out = this.lines.join('\n') + '\n\nCONSOLE / NETWORK\n' + (problems.join('\n') || '(none)');
    fs.writeFileSync(path.join(OUT, `result-${this.tag}.txt`), out);
    console.log(`\n===== RESULT ${this.tag} =====\n` + out);
    return this.lines.filter((l) => l.startsWith('AUTOMATED-FAIL')).map((l) => l.split('\n')[0]);
  }
}
export { expect, test, fs, path };
