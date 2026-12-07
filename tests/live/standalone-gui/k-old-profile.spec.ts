// Gate 3, spec k (old profile): the new build takes over the state an older build left (tools/make_profile.py, one
// profile per ladder rung in ASTRO_GATE3_PROFILES), on the real-shape tree that build worked on. Nothing is lost
// silently, nothing is written outside the allowed set, and the round-2 rules hold on old data.
import {
  ROOT, Srv, expect, fs, fwd, loadedLine, openPage, openStep, path, startServer, test,
} from './helpers/gate3';

const REFS = (process.env.ASTRO_GATE3_PROFILES || 'afa6398').split(/\s+/).filter(Boolean);

function disk(tree: string): Map<string, number> {
  const out = new Map<string, number>();
  const walk = (d: string) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) walk(p); else out.set(fwd(path.relative(tree, p)), fs.statSync(p).size);
    }
  };
  walk(tree);
  return out;
}
const allowed = (f: string) => /(^|\/)astro-id\.json$/.test(f) || /\.astro-id\.json$/.test(f) || /-annotated\//.test(f);

let srv: Srv;
test.afterEach(async () => { if (srv) await srv.stop(); });

for (const ref of REFS) {
  test(`k (${ref}): the new build takes over the old profile`, async ({ browser }) => {
    test.setTimeout(600_000);
    const A = path.join(ROOT, 'k', ref);
    const TREE = path.join(A, 'Photos and Videos', '2026');
    const data = path.join(A, 'data-copy');
    fs.rmSync(data, { recursive: true, force: true });
    fs.cpSync(path.join(A, 'data'), data, { recursive: true });          // the gate works on a copy of the profile
    const before = disk(TREE);
    srv = await startServer('k', [], { data });
    const w = await openPage(browser, { width: 1480, height: 1100 });
    const page = w.page;
    await page.goto(srv.url);

    // k1 + k5: previous runs list what the old build loaded, recounted as a load gives it today
    const runs = page.locator('#recentList');
    await expect(runs.locator('.li').first()).toContainText('2026 › blood moon');
    await expect(runs.locator('.li').first()).toContainText('5 photos');
    const parent = runs.locator('.li', { hasText: /2026 › tds-like/ });
    await expect(parent).toContainText('12 photos');                     // not the old recursive count
    // k2: the parent says where the solved night is
    await parent.getByRole('button', { name: 'Open' }).click();
    await expect(loadedLine(page)).toHaveText(/Loaded: tds-like · 12 photos/);
    await expect(page.locator('#folderinfo')).toContainText('The solved night is in the subfolder astro.');
    // k3: the night: labels back, its own site and offset, the viewer, no re-solve
    await page.getByRole('button', { name: 'Open it' }).click();
    await expect(loadedLine(page)).toHaveText(/Loaded: astro · 18 photos/);
    await expect(page.locator('#st1')).toContainText('Tierra del Sol');
    await expect(page.locator('#st2')).toContainText('+2559d11h08m');
    await expect(page.locator('#rows tbody tr.click:not(.wait)')).toHaveCount(15);
    expect(w.requests.filter((r) => r === 'POST api/solve')).toEqual([]);
    // k4: the old album is not offered (no album control in standalone), and nothing breaks; the saved site is one click
    await expect(page.getByText(/album/i).filter({ visible: true })).toHaveCount(0);
    await openStep(page, /1\. Location/);
    await expect(page.locator('#siteList')).toContainText('Tierra del Sol');
    // k6: the truth oracle
    const after = disk(TREE);
    const changed = [...after].filter(([f, n]) => before.get(f) !== n).map(([f]) => f).filter((f) => !allowed(f));
    expect(changed).toEqual([]);
    expect(w.problems).toEqual([]);
    await w.ctx.close();
  });
}
