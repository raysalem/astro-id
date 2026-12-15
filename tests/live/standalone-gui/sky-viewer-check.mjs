import { createRequire } from 'module';
const require = createRequire(process.cwd() + '/package.json');
const { chromium } = require('@playwright/test');
// Usage: node sky-viewer-check.mjs <port> <screenshot dir> <folder>  (astro-id serve on that port, <folder> loaded)
// Solves the folder in the page, opens every photo in the viewer, prints what it draws and saves a screenshot.
// Fails (exit 1) when a solved photo whose results hold names at the default confidence draws none, and (bug 03)
// when a photo saved as solved with object tags has no sky labels in its sidecar (an empty sidecar never passes).
const [,, port, outDir, folder] = process.argv;
const fs = require('fs');
const STATUS = new Set(['plate-solved', 'plate-solve failed', 'astro-review']);
const saved = (nm) => {   // what the photo's sidecar holds: names at the default confidence (65), its object tags
  const f = fs.readdirSync(folder).find((x) => x.startsWith(nm) && x.endsWith('.astro-id.json'));
  if (!f) return null;   // no sidecar: the photo did not save (or the name did not match): a failure
  const doc = JSON.parse(fs.readFileSync(`${folder}/${f}`, 'utf8'));
  const d = (doc.annotations || {})['astro-id'];
  return { labels: !!(d && d.items), names: d && d.items ? d.items.filter((i) => (i.score ?? 0) >= 65).length : 0,
           solved: (doc.tags || []).includes('plate-solved'),
           objectTags: (doc.tags || []).filter((t) => !STATUS.has(t)).length };
};
const b = await chromium.launch({ channel: 'chrome' });
const p = await (await b.newContext({ viewport: { width: 1500, height: 1100 } })).newPage();
p.on('pageerror', (e) => console.log('pageerror:', e.message));
await p.goto(`http://127.0.0.1:${port}/`);
await p.waitForSelector('#appVersion');
await p.waitForTimeout(3000);
console.log('version:', (await p.locator('#appVersion').innerText()).trim());
const sum = await p.locator('summary', { hasText: /3\. Plate solve/ }).first();
if (await sum.count()) { const open = await sum.evaluate((s) => s.parentElement.open); if (!open) await sum.click(); }
await p.getByRole('button', { name: /^Plate solve/ }).first().click();
await p.waitForFunction(() => /Done:/.test(document.getElementById('solveinfo').textContent), null, { timeout: 900000 });
console.log('solve:', await p.locator('#solveinfo').innerText());
await p.locator('#rowsBox').screenshot({ path: `${outDir}/_list.png` }).catch(() => {});
let bad = 0;
const names = await p.$$eval('#rows tbody tr[data-view]', (rs) => rs.map((r) => r.textContent));
for (let i = 0; i < names.length; i++) {
  await p.evaluate((i) => document.querySelectorAll('#rows tbody tr[data-view]')[i].click(), i);
  await p.waitForTimeout(3500);
  const meta = await p.locator('#vMeta').innerText().catch(() => '?');
  const texts = await p.$$eval('#vSvg text', (t) => t.map((x) => x.textContent));
  const nm = (names[i].match(/\d\d-[a-z0-9-]+/) || ['?'])[0];
  console.log(nm, '|', meta, '|', texts.join(', '));
  const dbg = await p.locator('#vDebugBtn').isVisible().catch(() => false);
  if (!dbg) { console.log('FAIL', nm, 'no Debug notes button'); bad++; }
  const sv = saved(nm);
  if (sv === null) { console.log('FAIL', nm, 'no saved results found for this photo'); bad++; }
  else if (sv.solved && sv.objectTags > 0 && !sv.labels && !/not solved|skipped/.test(names[i])) {
    console.log('FAIL', nm, `saved as solved with ${sv.objectTags} object tags but its sidecar holds no sky labels`); bad++;
  } else if (sv.names > 0 && texts.length === 0) { console.log('FAIL', nm, `${sv.names} names saved at 65+, none drawn`); bad++; }
  await p.locator('#sv').screenshot({ path: `${outDir}/${nm}.png` }).catch(async () => p.screenshot({ path: `${outDir}/${nm}.png` }));
  await p.keyboard.press('Escape'); await p.waitForTimeout(500);
}
await p.close(); await b.close();
process.exit(bad ? 1 : 0);
