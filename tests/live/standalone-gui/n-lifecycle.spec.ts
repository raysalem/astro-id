// Gate 3, spec n (lifecycle), on the real-shape tree (fixtures/realshape.py): the address is the bare port, F5 always
// works (also after a restart), a restart mid-solve is said in words, two tabs, tab closed and reopened.
// Owner decisions asserted here: 2026-12-05 "the address is just the port" and "the badge is one plain thing".
import { Browser } from '@playwright/test';
import {
  ROOT, Srv, expect, fs, fwd, loadFolder, loadedLine, openPage, openStep, path, startServer, test, typePath,
} from './helpers/gate3';

const A = path.join(ROOT, 'n');
const TREE = fwd(path.join(A, 'Photos and Videos', '2026'));
const NIGHT = `${TREE}/tds-like/astro`;
const DATA = path.join(A, 'data');
const REPO = path.resolve(process.env.ASTRO_GATE3_REPO || path.join(__dirname, '..', '..', '..'));
const VERSION = /^version = "([^"]+)"/m.exec(fs.readFileSync(path.join(REPO, 'pyproject.toml'), 'utf8'))![1];
const RELEASE = /__release__ = "([^"]+)"/.exec(fs.readFileSync(path.join(REPO, 'astro_id', '__init__.py'), 'utf8'))![1];

let srv: Srv;
test.afterEach(async () => { if (srv) await srv.stop(); });

/** Stops the server and starts it again on the same port. `downMs`: how long it stays down first. A person who
 *  restarts astro-id (Ctrl+C, run the command again) leaves it down for seconds, several page polls; a 2 s restart
 *  hid ISSUES B-P18 (the page gave up after two failed fetches and only F5 brought it back). */
async function restart(port: number, downMs = 0) {
  await srv.stop();
  if (downMs) await new Promise((r) => setTimeout(r, downMs));
  srv = await startServer('n', [], { port, data: DATA });
}

test('n1 decision 2026-12-05: the address is the bare port; the badge is the version id "astro-id-<version>-<sha>" (2026-12-06)', async ({ browser }) => {
  srv = await startServer('n', [], { data: DATA });
  expect(srv.url).toMatch(/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const w = await openPage(browser);
  await w.page.goto(srv.url);
  await expect(w.page).toHaveURL(srv.url);                        // what the browser shows: no secret in it
  await expect(w.page.locator('#appVersion')).toHaveText(new RegExp(`^astro-id-${VERSION.replace(/\./g, '\\.')}(-[0-9a-f]{4,40}\\+?)?$`));
  await expect(w.page.locator('#appVersion')).toHaveAttribute('title', `released ${RELEASE}`);
  const cookies = await w.ctx.cookies();
  expect(cookies.find((c) => c.name === 'astro_id')).toMatchObject({ httpOnly: true, sameSite: 'Strict' });
  expect(w.problems).toEqual([]);
  await w.ctx.close();
});

test('n2: F5 five times, restart the server, F5 again: the page loads with the same folder', async ({ browser }) => {
  srv = await startServer('n', [], { data: DATA });
  const w = await openPage(browser);
  await w.page.goto(srv.url);
  await loadFolder(w.page, NIGHT, /astro · 18 photos/);
  await expect(w.page, 'the address stays the bare port after a load').toHaveURL(srv.url);
  for (let i = 0; i < 5; i++) {
    await w.page.reload();
    await expect(loadedLine(w.page)).toHaveText(/astro · 18 photos/);
    await expect(w.page).toHaveURL(srv.url);
  }
  await restart(srv.port);
  await w.page.reload();
  await expect(loadedLine(w.page)).toHaveText(/astro · 18 photos/);
  await expect(w.page, 'decision 2026-12-05: what the browser shows is the bare port').toHaveURL(srv.url);
  await w.page.locator('#rows tbody tr.click:not(.wait)').first().click();      // the viewer's photo is remembered too, not in the address
  await expect(w.page.locator('#vSvg text').first()).toBeVisible({ timeout: 30_000 });
  const at = await w.page.locator('#vPos').innerText();
  await w.page.reload();
  await expect(w.page.locator('#vPos')).toHaveText(at);
  await expect(w.page).toHaveURL(srv.url);
  await expect(w.page.locator('#st1')).toContainText('Tierra del Sol');
  // while the server is down for the restart, the page's polls are refused: expected, nothing else is
  expect(w.problems.filter((p) => !/ERR_CONNECTION_REFUSED/.test(p))).toEqual([]);
  await w.ctx.close();
});

test('n3: a restart mid-solve is said in words and offers to solve the rest (R2-05); F5 while solving rejoins the solve', async ({ browser }) => {
  srv = await startServer('n', [], { data: DATA });
  const w = await openPage(browser);
  await w.page.goto(srv.url);
  await loadFolder(w.page, NIGHT, /astro · 18 photos/);
  await openStep(w.page, /3\. Plate solve/);
  // the night is partly solved (15 / 18 in the fixture): owner default R2-05, the button solves only the rest
  await w.page.getByRole('button', { name: /^Solve the 3 photos left$/ }).click();
  await expect(w.page.locator('#solveNow')).toContainText(/Solving \d+ of 3/);
  await expect(w.page.locator('#rows tbody tr')).toHaveCount(18);
  await w.page.reload();                                          // F5 while solving: the run is taken over, rows and all
  await expect(w.page.locator('#solveNow')).toContainText(/Solving \d+ of 3/, { timeout: 30_000 });
  await expect(w.page.locator('#rows tbody tr')).toHaveCount(18);
  await expect(w.page.getByRole('button', { name: 'Stop', exact: true })).toBeVisible();
  await restart(srv.port, 6_000);                                 // down for 6 s, as when a person restarts it
  await expect(w.page.locator('#solveinfo')).toContainText(/The plate solve was lost: astro-id was restarted/, { timeout: 30_000 });
  await expect(w.page.locator('#facet'), 'astro-id answers again: the "not answering" note goes').not.toContainText(/not answering/);
  await w.page.getByRole('button', { name: /^Solve the \d photos? left$/ }).click();   // without F5: the rest solves
  await expect(w.page.locator('#solveNow')).toContainText(/Solving \d+ of [1-3]\b/);
  await w.ctx.close();
});

test('n4: two tabs on one server, and a tab closed and reopened, show the folder the server holds; a closed tab lets go at once (0.3.3)', async ({ browser }) => {
  srv = await startServer('n', [], { data: DATA });
  const w = await openPage(browser);
  await w.page.goto(srv.url);
  await loadFolder(w.page, NIGHT, /astro · 18 photos/);
  const two = await w.ctx.newPage();
  await two.goto(srv.url);
  await expect(loadedLine(two)).toHaveText(/astro · 18 photos/);
  // owner 2026-12-06 (0.3.3): the second tab may not load while the first holds astro-id, in plain words ...
  await typePath(two, NIGHT);
  await two.getByRole('button', { name: 'Use', exact: true }).click();
  await expect(two.locator('#loadinfo')).toContainText('open in another browser tab, and only one tab can use it at a time');
  // ... and once the first tab is closed it loads at once, not after three minutes
  const closed = w.page.waitForEvent('close');
  await w.page.close({ runBeforeUnload: true });
  await closed;
  await expect(async () => {
    await two.getByRole('button', { name: 'Use', exact: true }).click();
    await expect(two.locator('#loadinfo')).not.toContainText('another browser tab', { timeout: 2_000 });
  }).toPass({ timeout: 15_000 });
  await expect(loadedLine(two)).toHaveText(/astro · 18 photos/);
  const back = await w.ctx.newPage();
  await back.goto(srv.url);
  await expect(loadedLine(back)).toHaveText(/astro · 18 photos/);
  await w.ctx.close();
});

test('n5: started on a parent folder ("astro-id serve <folder>", as the dev hub does): open a night, restart, F5: the night, not the start folder', async ({ browser }) => {
  srv = await startServer('n', [TREE], { data: DATA });
  const w = await openPage(browser);
  await w.page.goto(srv.url);
  await expect(loadedLine(w.page)).toHaveText(/Loaded: 2026 · 0 photos/);
  await loadFolder(w.page, NIGHT, /astro · 18 photos/);
  const port = srv.port;
  await srv.stop();
  srv = await startServer('n', [TREE], { port, data: DATA });
  await w.page.reload();
  await expect(loadedLine(w.page)).toHaveText(/astro · 18 photos/);
  await expect(w.page).toHaveURL(srv.url);
  expect(w.problems.filter((p) => !/ERR_CONNECTION_REFUSED/.test(p))).toEqual([]);
  await w.ctx.close();
});
