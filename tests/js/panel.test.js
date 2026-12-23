// Logic of the panel (index.html) that can run without a DOM: pulled out of the page source and evaluated.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {en} = require("./i18n-env.js");   // t, th, tx, raw: the page's word helpers, English
const EN = JSON.stringify(en);   // the English words (moved out of the page into i18n/en.json)

const html = fs.readFileSync(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "index.html"), "utf8").replace(/\r\n/g, "\n");   // a Windows checkout (autocrlf) has CRLF

function between(a, b) {
  const i = html.indexOf(a), j = html.indexOf(b, i);
  assert.ok(i >= 0 && j > i, `markers not found: ${a} .. ${b}`);
  return html.slice(i, j);
}

function load(mode, cut) {
  const src = between("const MAX_INDEXED", "const nSave") + "const nSave = (r) => searchMode() ? indexedCount(r) : r.objects.filter(saved).length;"
    + "\nreturn {indexedCount, indexable, nSave};";
  const saved = (o) => o.tag && (o.confidence || 0) >= cut;
  const searchMode = () => mode === "searchable";
  return new Function("saved", "searchMode", src)(saved, searchMode);
}

const objs = [
  {name: "Orion", confidence: 90, tag: true, items: 1},
  {name: "M42", confidence: 80, tag: true, items: 1},
  {name: "Faint", confidence: 80, tag: true, items: 0},      // saved by the cut but no sky label item: not indexed
  {name: "Low", confidence: 40, tag: true, items: 1},        // below the cut
  {name: "Betelgeuse", confidence: 95, tag: false, items: 1} // covered by its constellation
];

test("object tag count = saved objects that have a sky label item (what Facet will index)", () => {
  const P = load("searchable", 65);
  assert.equal(P.indexedCount({objects: objs}), 2);
  assert.equal(P.nSave({objects: objs}), 2);
  assert.equal(load("searchable", 30).indexedCount({objects: objs}), 3);
});

test("older Facet (plain-tag fallback) still counts every saved object tag", () => {
  assert.equal(load("tags", 65).nSave({objects: objs}), 3);
});

test("an object name used twice counts its items once; Facet keeps at most 200", () => {
  const P = load("searchable", 0);
  assert.equal(P.indexedCount({objects: [{name: "a", confidence: 90, tag: true, items: 2}, {name: "a", confidence: 80, tag: true, items: 2}]}), 2);
  const many = Array.from({length: 250}, (_, i) => ({name: "n" + i, confidence: 90, tag: true, items: 1}));
  assert.equal(P.indexedCount({objects: many}), 200);
});

test("the page uses non-overlapping pollers, no setInterval, and locks its action buttons when stale", () => {
  const script = html.split("<script>").slice(-1)[0];
  assert.ok(!/setInterval\(/.test(script), "no setInterval in the page script");
  assert.match(script, /makePoller\(poll, 1500\)/);
  assert.match(script, /makePoller\(pollExport, 800\)/);
  assert.match(script, /function lockActions\(\)/);
  assert.match(script, /if \(e\.transient\)/);
});

// The top status (drawStatus): run the page's own function against stub elements.
function statusPanel() {
  const B = require(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "bridge.js"));
  const el = {}; const $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", className: "", title: "", disabled: false});
  const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
  const src = between("function drawStatus()", "$(\"reload\").onclick");
  const mk = new Function("B", "$", "plural", "NONCE", "S",
    "let facetTarget, loadedKey, loadedLabel, photos, curWhat, curCount, curSmart, curNote, ctxSeen, loadingNow, lastManual, scopeReq;\n"
    + src + "\nreturn {draw(s){({facetTarget, loadedKey, loadedLabel, photos, curWhat, curCount, curSmart, curNote, ctxSeen, loadingNow, lastManual, scopeReq} = Object.assign({facetTarget:null, loadedKey:'', loadedLabel:'', photos:[], curWhat:'', curCount:null, curSmart:null, curNote:'', ctxSeen:true, loadingNow:false, lastManual:null, scopeReq:null}, s)); drawStatus();}};");
  const api = mk(B, $, plural, "nonce", {});
  return {el, draw: api.draw, B};
}
const album = (id) => ({kind: "album", key: "album:" + id, album_id: id});
const six = Array.from({length: 18}, () => ({}));

test("status: nothing loaded -> one line and a Load button naming what Facet shows", () => {
  const p = statusPanel();
  p.draw({facetTarget: album(6), curWhat: "Album Astro test (fixed)", curCount: 18});
  assert.equal(p.el.stLoadedText.textContent, "Nothing loaded yet.");
  assert.equal(p.el.loadFacet.hidden, false);
  assert.equal(p.el.loadFacet.textContent, "Load Album Astro test (fixed) (18 photos)");
  assert.equal(p.el.stShowing.hidden, true);
});

test("status: loaded and it IS what Facet shows -> tick, no load button, Reload link", () => {
  const p = statusPanel();
  p.draw({facetTarget: album(6), loadedKey: "album:6", loadedLabel: "Album Astro test (fixed)", photos: six, curWhat: "Album Astro test (fixed)", curCount: 18, lastManual: [1]});
  assert.equal(p.el.stLoadedText.textContent, "Loaded: Album Astro test (fixed) · 18 photos ✓");
  assert.equal(p.el.loadFacet.hidden, true);
  assert.equal(p.el.stShowing.hidden, true);
  assert.equal(p.el.reload.hidden, false);
});

test("status: loaded, Facet moved to another album -> loaded line unchanged, 'Facet is showing', 'Load ... instead'", () => {
  const p = statusPanel();
  p.draw({facetTarget: album(7), loadedKey: "album:6", loadedLabel: "Album Astro test (fixed)", photos: six, curWhat: "Album Trip", curCount: 40});
  assert.equal(p.el.stLoadedText.textContent, "Loaded: Album Astro test (fixed) · 18 photos");
  assert.equal(p.el.stShowing.hidden, false);
  assert.equal(p.el.stShowingText.textContent, "Album Trip (40 photos)");
  assert.equal(p.el.loadFacet.textContent, "Load Album Trip instead");
  assert.equal(p.el.loadFacet.hidden, false);
  assert.equal(p.el.reload.hidden, true);
});

test("status: Facet shows nothing loadable (Albums list, Add-ons) -> say so, keep the loaded line", () => {
  const p = statusPanel();
  p.draw({facetTarget: null, loadedKey: "album:6", loadedLabel: "Album Astro test (fixed)", photos: six});
  assert.equal(p.el.stLoadedText.textContent, "Loaded: Album Astro test (fixed) · 18 photos");
  assert.equal(p.el.loadFacet.hidden, true);
  assert.equal(p.el.facetHint.textContent, "Open an album, a folder or a photo in Facet, or pick one here:");
  const q = statusPanel();
  q.draw({facetTarget: null});
  assert.equal(q.el.stLoadedText.textContent, "Nothing loaded yet.");
  assert.equal(q.el.facetHint.textContent, "Open an album, a folder or a photo in Facet, or pick one here:");
});

// ---------------------------------------------------------------- self-update (B-P8) ---
// The page's own update code (applyUpdate / restartAndWait / checkVersion), run against a scripted api/state and
// api/restart. Fake pollers and an instant sleep; `server` is what api/state answers, in order.
function updatePanel(opts) {
  const real = require(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "bridge.js"));
  let clock = 0;
  const pollers = [];
  const B = Object.assign({}, real, {
    makePoller: (fn, ms) => { const p = {fn, ms, running: false, start() { this.running = true; }, stop() { this.running = false; }}; pollers.push(p); return p; },
    waitForBoot: (get, boot, o) => real.waitForBoot(get, boot, Object.assign({}, o, {sleep: async () => { clock += 600; }, now: () => clock})),
  });
  const el = {}; const $ = (id) => (el[id] = el[id] || {hidden: true, textContent: ""});
  const calls = [], stale = [], replaced = [];
  const states = (opts.states || []).slice();
  const API = {
    call: async (p, body) => {
      calls.push(p);
      if (p === "api/restart") { if (opts.restart instanceof Error) throw opts.restart; return opts.restart || {restart: true}; }
      if (p === "api/state") {
        if (!states.length) throw new Error("Failed to fetch");
        const s = states.length > 1 ? states.shift() : states[0];
        if (s instanceof Error) throw s;
        return s;
      }
      throw new Error("unexpected " + p);
    },
  };
  const location = {search: opts.search || "?nonce=abcdefgh", href: "http://h/addons/astro-id/ui/" + (opts.search || "?nonce=abcdefgh"),
                    replace: (u) => replaced.push(u)};
  const src = between("const RELOADED", "const versionPoller");
  const mk = new Function("B", "$", "API", "PAGE_VERSION", "location", "markStale",
    "let serverStale = false, updating = null, initDone = true, state = {};\n" + src
    + "\nreturn {checkVersion, get updating() { return updating; }, get state() { return state; }};");
  const page = mk(B, $, API, opts.page || "2026-11-14.2", location, (m, n) => stale.push([m, n]));
  return {page, el, calls, stale, replaced, pollers, B: real};
}
const st = (pv, u) => ({page_version: pv, update: u === null ? undefined : Object.assign({supported: true, boot: "b0", code_changed: false, busy: null, unsaved: false, disk_page_version: "2026-11-14.2"}, u)});

test("update: page newer than the add-on -> 'Updating Astro…', api/restart, wait for a new boot, no stop/open", async () => {
  const p = updatePanel({states: [st("2026-11-14.1", {boot: "b0"}), st("2026-11-14.2", {boot: "b1"})]});
  const run = p.page.checkVersion(st("2026-11-14.1", {boot: "b0", code_changed: true}));
  assert.ok(p.page.updating, "api() calls wait while the add-on restarts");
  assert.equal(p.el.update.textContent, "Updating Astro…");
  assert.equal(p.el.update.hidden, false);
  await run;
  assert.deepEqual(p.calls, ["api/restart", "api/state", "api/state"]);
  assert.equal(p.page.updating, null);
  assert.equal(p.el.update.hidden, true);
  assert.deepEqual(p.stale, []);
  assert.deepEqual(p.replaced, []);
  assert.equal(p.page.state.update.boot, "b1");
});

test("update: python-only change (same page version, code changed on disk) -> restart too", async () => {
  const p = updatePanel({states: [st("2026-11-14.2", {boot: "b1"})]});
  await p.page.checkVersion(st("2026-11-14.2", {boot: "b0", code_changed: true}));
  assert.deepEqual(p.calls, ["api/restart", "api/state"]);
  assert.deepEqual(p.stale, []);
});

test("update: a running solve -> 'Astro will update after this solve.', no restart until it ends", async () => {
  const p = updatePanel({states: [st("2026-11-14.2", {boot: "b1"})]});
  await p.page.checkVersion(st("2026-11-14.1", {code_changed: true, busy: "solve"}));
  assert.deepEqual(p.calls, []);
  assert.equal(p.el.update.textContent, "Astro will update after this solve.");
  const wait = p.pollers.find((x) => x.ms === 3000);
  assert.ok(wait.running, "asks again every 3 s");
  // the solve ended: the next check restarts
  p.calls.length = 0;
  const p2 = updatePanel({states: [st("2026-11-14.2", {boot: "b1"})]});
  await p2.page.checkVersion(st("2026-11-14.1", {code_changed: true, busy: null}));
  assert.deepEqual(p2.calls, ["api/restart", "api/state"]);
});

test("update: an export -> its own words; a refusal race (busy at api/restart) -> wait, not an error", async () => {
  const p = updatePanel({});
  await p.page.checkVersion(st("2026-11-14.1", {code_changed: true, busy: "export"}));
  assert.equal(p.el.update.textContent, "Astro will update after this export.");
  const q = updatePanel({restart: {restart: false, reason: "busy", busy: "solve"}});
  await q.page.checkVersion(st("2026-11-14.1", {code_changed: true}));
  assert.deepEqual(q.calls, ["api/restart"]);
  assert.equal(q.el.update.textContent, "Astro will update after this solve.");
  assert.deepEqual(q.stale, []);
});

test("update: this page is old too and the results are unsaved -> ask for Save to Facet first (a reload would hide them)", async () => {
  const p = updatePanel({page: "2026-11-14.1"});
  await p.page.checkVersion(st("2026-11-14.1", {code_changed: true, unsaved: true, disk_page_version: "2026-11-14.2"}));
  assert.deepEqual(p.calls, []);
  assert.equal(p.el.update.textContent, "Astro will update after you save these results to Facet.");
  // saved (or the page is current): restart, then the old page reloads itself with the nonce kept
  const q = updatePanel({page: "2026-11-14.1", states: [st("2026-11-14.2", {boot: "b1"})]});
  await q.page.checkVersion(st("2026-11-14.1", {code_changed: true, unsaved: false}));
  assert.deepEqual(q.calls, ["api/restart", "api/state"]);
  assert.deepEqual(q.replaced, ["http://h/addons/astro-id/ui/?nonce=abcdefgh&astro_reloaded=1"]);
});

test("update: the add-on is newer than the page -> the page reloads itself once, then says reopen", async () => {
  const p = updatePanel({page: "2026-11-14.1"});
  await p.page.checkVersion(st("2026-11-14.2", {}));
  assert.deepEqual(p.calls, []);
  assert.equal(p.replaced.length, 1);
  assert.match(p.replaced[0], /nonce=abcdefgh&astro_reloaded=1$/);
});

test("update: an add-on too old to restart itself -> one sentence with the two clicks", async () => {
  const p = updatePanel({});
  await p.page.checkVersion({page_version: "2026-11-14.1"});
  assert.deepEqual(p.calls, []);
  assert.equal(p.stale.length, 1);
  assert.equal(p.stale[0][0], "Astro needs one restart to update: on Facet's Add-ons page click Stop, then Open.");
});

test("update: the add-on never comes back -> one accurate sentence, not a hang", async () => {
  const p = updatePanel({states: [new Error("Failed to fetch")]});
  await p.page.checkVersion(st("2026-11-14.1", {code_changed: true}));
  assert.equal(p.calls[0], "api/restart");
  assert.ok(p.calls.length > 10, "kept asking until the timeout");
  assert.equal(p.page.updating, null);
  assert.equal(p.stale.length, 1);
  assert.equal(p.stale[0][0], "Astro did not come back after updating: on Facet's Add-ons page click Stop, then Open.");
  assert.equal(p.stale[0][1], "", "no second, contradicting note");
  assert.equal(p.el.update.hidden, true);
});

// ------------------------------------------------------------- B-P10: safe self-update ---
const FAILED = "An update to Astro is not ready yet; still running the previous version.";
const BROKEN = "An update to Astro did not start; Astro will try again as soon as its files change.";
const bad = {reason: "api/state answered HTTP 500: AttributeError: 'App' object has no attribute 'loaded_summary'", at: "2026-11-15T10:00:00"};

test("B-P10: the new code failed its trial run -> one calm line, no restart, nothing locked, asks again every 10 s", async () => {
  const p = updatePanel({});
  await p.page.checkVersion(st("2026-11-14.2", {update_failed: bad}));
  assert.deepEqual(p.calls, [], "no api/restart onto code that cannot serve");
  assert.equal(p.el.update.textContent, FAILED);
  assert.equal(p.el.update.hidden, false);
  assert.deepEqual(p.stale, [], "no Stop/Open, no locked buttons");
  assert.ok(!/Stop|Open/.test(p.el.update.textContent));
  const slow = p.pollers.find((x) => x.ms === 10000);
  assert.ok(slow && slow.running, "keeps an eye on it");
  // also when this page is newer than the running add-on (the incident: page and server both edited)
  const q = updatePanel({page: "2026-11-15.2"});
  await q.page.checkVersion(st("2026-11-15.1", {update_failed: bad}));
  assert.deepEqual(q.calls, []);
  assert.equal(q.el.update.textContent, FAILED);
  assert.deepEqual(q.stale, []);
});

test("B-P10: files fixed -> the line goes while it is tried, then the update runs by itself", async () => {
  const p = updatePanel({states: [st("2026-11-14.2", {boot: "b0", pending: true}), st("2026-11-14.2", {boot: "b0", code_changed: true}), st("2026-11-14.2", {boot: "b1"})]});
  await p.page.checkVersion(st("2026-11-14.2", {update_failed: bad}));
  assert.equal(p.el.update.textContent, FAILED);
  const slow = p.pollers.find((x) => x.ms === 10000), fast = p.pollers.find((x) => x.ms === 3000);
  assert.equal(await slow.fn(), false, "pending: the slow poller hands over");     // api/state -> pending
  assert.equal(p.el.update.hidden, true, "nothing shown while the new code settles and is tried");
  assert.ok(fast.running);
  assert.equal(await fast.fn(), false);                                              // api/state -> ready: restart
  assert.deepEqual(p.calls, ["api/state", "api/state", "api/restart", "api/state"]);
  assert.equal(p.page.state.update.boot, "b1");
  assert.equal(p.el.update.hidden, true);
  assert.deepEqual(p.stale, []);
});

test("B-P10: new code still settling (mid-edit) -> nothing shown, no restart, asks again in 3 s", async () => {
  const p = updatePanel({page: "2026-11-15.2"});
  await p.page.checkVersion(st("2026-11-15.1", {pending: true}));
  assert.deepEqual(p.calls, []);
  assert.equal(p.el.update.hidden, true);
  assert.deepEqual(p.stale, [], "a newer page waits for the code instead of saying Stop/Open");
  assert.ok(p.pollers.find((x) => x.ms === 3000).running);
});

test("B-P10: api/restart refuses (not ready / failed) -> the matching line, not an error", async () => {
  const p = updatePanel({restart: {restart: false, reason: "update_failed", update_failed: bad}});
  await p.page.checkVersion(st("2026-11-14.2", {code_changed: true}));
  assert.deepEqual(p.calls, ["api/restart"]);
  assert.equal(p.el.update.textContent, FAILED);
  assert.deepEqual(p.stale, []);
  const q = updatePanel({restart: {restart: false, reason: "pending"}});
  await q.page.checkVersion(st("2026-11-14.2", {code_changed: true}));
  assert.equal(q.el.update.hidden, true);
  assert.ok(q.pollers.find((x) => x.ms === 3000).running);
});

test("B-P10: passed its trial but stopped after the switch -> the keeper answers; its line, no Stop/Open, no 45 s wait", async () => {
  const fb = {page_version: "2026-11-14.2", fallback: true, update: {supported: true, fallback: true, boot: "fallback-1", code_changed: false, pending: false, update_failed: bad}};
  const p = updatePanel({states: [fb]});
  await p.page.checkVersion(st("2026-11-14.2", {boot: "b0", code_changed: true}));
  assert.deepEqual(p.calls, ["api/restart", "api/state"], "the first answer after the restart is the keeper's");
  assert.equal(p.el.update.textContent, BROKEN);
  assert.deepEqual(p.stale, []);
  assert.ok(p.pollers.find((x) => x.ms === 10000).running, "tries again when the files change");
});

test("update: same code everywhere -> nothing shown, nothing called", async () => {
  const p = updatePanel({});
  await p.page.checkVersion(st("2026-11-14.2", {}));
  assert.deepEqual(p.calls, []);
  assert.deepEqual(p.stale, []);
  assert.equal(p.el.update.hidden, true);
});

test("one word for astro-id's per-object output: object tags (no 'searchable names' or 'Astro tags')", () => {
  const ui = html.replace(/<script>[\s\S]*?<\/script>/g, "");
  assert.match(ui, /Save object tags/);
  assert.match(ui, /<dt[^>]*>Object tags<\/dt>/);
  assert.doesNotMatch(ui, /searchable name|Make names searchable|Astro tags/i);
});

test("B-P11: the save line says when tags were left because Facet does not say who wrote them", () => {
  assert.match(html, /d\.tags_unknown_owner \?/);
  assert.match(EN, /this Facet does not say who wrote them, so they may be yours/);
});

// ------------------------------------------------- B-P9: a held set on open / reload / restart ---
// The page's own restoreLoaded + drawStatus against a scripted api/loaded: the first status line must be
// "Loaded: ... ✓" on the album page, never "Nothing loaded yet." for a set the add-on still holds.
function restorePanel(server) {
  const B = require(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "bridge.js"));
  const el = {}; const $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", className: "", title: "", disabled: false});
  const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
  const calls = [];
  const api = async (p) => { calls.push(p); if (p !== "api/loaded") throw new Error("unexpected " + p); return server.loaded; };
  const src = between("async function restoreLoaded()", "function onContext(") + between("function drawStatus()", "$(\"reload\").onclick");
  const mk = new Function("B", "$", "plural", "NONCE", "api", "S",
    "let state = S.state, facetTarget = null, loadedKey = '', loadedLabel = '', loadedAlbum = null, photos = [], curWhat = '', curCount = null,"
    + " curSmart = null, curNote = '', ctxSeen = true, loadingNow = false, lastManual = null, scopeReq = null, lastAlbumId = null;\n"
    + "function loaded(d) { photos = d.photos; }\n" + src
    + "\nreturn {restoreLoaded, drawStatus, show(t, what, n) { facetTarget = t; curWhat = what; curCount = n; drawStatus(); },"
    + " get v() { return {loadedKey, loadedLabel, loadedAlbum, lastManual, scopeReq, lastAlbumId, photos}; }};");
  return {page: mk(B, $, plural, "nonce", api, server), el, calls};
}
const heldAlbum = {key: "album:6", label: "Album Astro test (fixed)", album: {id: 6, name: "Astro test (fixed)"}, via: "photos", body: {album_id: 6}};

test("B-P9: panel opened on the album the add-on holds -> 'Loaded: Album ... · 18 photos ✓' at once, no Load button", async () => {
  const p = restorePanel({state: {loaded: {key: "album:6", label: heldAlbum.label, album: heldAlbum.album, count: 18}},
                          loaded: {photos: six, folders: {}, loaded: heldAlbum}});
  await p.page.restoreLoaded();
  p.page.drawStatus();                                   // init draws before any Facet context arrives
  assert.equal(p.el.stLoadedText.textContent, "Loaded: Album Astro test (fixed) · 18 photos");
  p.page.show(album(6), "Album Astro test (fixed)", 18); // the album page's context
  assert.equal(p.el.stLoadedText.textContent, "Loaded: Album Astro test (fixed) · 18 photos ✓");
  assert.equal(p.el.loadFacet.hidden, true);
  assert.equal(p.el.reload.hidden, false, "Reload works for a restored set");
  assert.equal(p.page.v.lastAlbumId, 6, "a photo of the album opened next is offered as that album");
  // Facet moved on: the c-state pair, the loaded line unchanged
  p.page.show(album(7), "Album Trip", 40);
  assert.equal(p.el.stLoadedText.textContent, "Loaded: Album Astro test (fixed) · 18 photos");
  assert.equal(p.el.loadFacet.textContent, "Load Album Trip instead");
});

test("B-P9: nothing held (fresh add-on) -> no api/loaded call, 'Nothing loaded yet.'", async () => {
  const p = restorePanel({state: {loaded: null}, loaded: null});
  await p.page.restoreLoaded();
  p.page.show(album(6), "Album Astro test (fixed)", 18);
  assert.deepEqual(p.calls, []);
  assert.equal(p.el.stLoadedText.textContent, "Nothing loaded yet.");
});

test("B-P9: init restores the held set before the first status line and before contexts are handled", () => {
  const init = between("async function init()", "function onContext(");
  const r = init.indexOf("await restoreLoaded()"), d = init.indexOf("initDone = true"), s = init.indexOf("drawStatus();");
  assert.ok(r > 0 && r < d && d < s, "restoreLoaded -> initDone -> drawStatus");
  assert.match(html, /api\("api\/photos", Object\.assign\(\{\}, body, \{loaded: \{key: key, label: label, album: album\}\}\)\)/);
  assert.match(html, /loaded: \{key: B\.scopeKey\(req\), label: scopeLabel\(req\), album: null\}/);
  assert.doesNotMatch(html.split("<main>")[1].split("</main>")[0], /<b id="stLoadedText">Nothing loaded yet\.<\/b>/,
    "the static placeholder must not claim nothing is loaded before init knows");
});

// ------------------------------------------------- Undo what Astro saved (api/undo) ---
// The page's own undo block against stub elements and a scripted api/undo: dry run -> one inline confirmation line ->
// Confirm -> the save line reports what was removed, Facet refreshes, the sky-label controls re-read.
function undoPanel(opts) {
  const el = {};
  const $ = (id) => (el[id] = el[id] || {hidden: id === "undoBox" || id === "undoGo", textContent: "", innerHTML: "", disabled: false, checked: id === "undoScopeTicked"});
  const pagePlural = (n, one, many) => `${n} ${n === 1 ? one : (many || one + "s")}`;
  const esc = (s) => String(s ?? "");
  const calls = [], refreshed = [], sky = [];
  const api = async (p, body) => {
    calls.push([p, body]);
    if (p !== "api/undo") throw new Error("unexpected " + p);
    const a = body.dry_run ? opts.dry : opts.done;
    if (a instanceof Error) throw a;
    return a;
  };
  const bridge = {refresh: (paths) => refreshed.push(paths)};
  const src = between("/* ---- undo (start)", "/* ---- undo (end) */");
  const mk = new Function("$", "api", "esc", "plural", "bridge", "S", "skyContext",
    "let state = S.state, photos = S.photos, review = S.review || [], toSave = new Set(S.toSave || []), serverStale = !!S.stale,"
    + " lastCtx = {photo: S.photos[0] && S.photos[0].path}, skyPhoto = 'x';\n"
    + "const selected = () => photos.filter((p) => p._on).map((p) => p.path);\n"
    + "const LOCAL = false, saveWord = (again) => again ? 'Save to Facet again' : 'Save to Facet';\n" + src
    + "\nreturn {drawUndo, undoAsk, undoConfirm, undoQuestion, undoDone, undoMark, get pending() { return undoPending; }};");
  const page = mk($, api, esc, pagePlural, bridge, opts, (p) => sky.push(p));
  return {page, el, calls, refreshed, sky};
}
const uPhotos = (led) => ["a.jpg", "b.jpg", "c.jpg"].map((p, i) => ({path: p, _on: i < 2, ledger: led[i] ? {status: "solved"} : null}));
const dry = {dry_run: true, photos: 3, object_tags: 32, status_tags: 3, sky_labels: 3, errors: 0,
             not_removed: {yours: 0, other_writer: 0, failed: 0, no_route: 0, total: 0}, reports: []};

test("undo: the confirmation line, word for word", () => {
  const p = undoPanel({state: {can_write: true}, photos: uPhotos([1, 1, 1])});
  assert.equal(p.page.undoQuestion(dry), "Remove 32 object tags, 3 status tags and the sky labels from 3 photos? Your own tags stay.");
  assert.equal(p.page.undoQuestion({photos: 1, object_tags: 0, status_tags: 1, sky_labels: 0}), "Remove 1 status tag from 1 photo? Your own tags stay.");
  assert.equal(p.page.undoQuestion({photos: 2, object_tags: 0, status_tags: 2, sky_labels: 2}), "Remove 2 status tags and the sky labels from 2 photos? Your own tags stay.");
  assert.equal(p.page.undoQuestion({photos: 0, object_tags: 0, status_tags: 0, sky_labels: 0}), null);
});

test("undo: nothing recorded for the loaded set -> disabled with the reason; read-only -> its own reason", () => {
  const p = undoPanel({state: {can_write: true}, photos: uPhotos([0, 0, 0])});
  p.page.drawUndo();
  assert.equal(p.el.undoBtn.disabled, true);
  assert.equal(p.el.undoWhy.textContent, "Nothing Astro saved is recorded for the loaded photos.");
  assert.equal(p.el.undoRow.hidden, false);
  const q = undoPanel({state: {can_write: false}, photos: uPhotos([1, 0, 0])});
  q.page.drawUndo();
  assert.equal(q.el.undoBtn.disabled, true);
  assert.equal(q.el.undoWhy.textContent, "Read-only: Astro has no Facet credential.");
  const r = undoPanel({state: {can_write: true}, photos: uPhotos([0, 1, 0])});
  r.page.drawUndo();
  assert.equal(r.el.undoBtn.disabled, false);
  assert.equal(r.el.undoWhy.textContent, "");
  const s = undoPanel({state: {can_write: true}, photos: []});
  s.page.drawUndo();
  assert.equal(s.el.undoRow.hidden, true, "nothing loaded: no undo line at all");
  // saved in this session (not in the listing) enables it; undone in this session disables it again
  r.page.undoMark.set("b.jpg", false); r.page.drawUndo();
  assert.equal(r.el.undoBtn.disabled, true);
  r.page.undoMark.set("a.jpg", true); r.page.drawUndo();
  assert.equal(r.el.undoBtn.disabled, false);
});

test("undo: click -> dry run of the ticked photos -> one line with Confirm / Cancel; nothing written yet", async () => {
  const p = undoPanel({state: {can_write: true}, photos: uPhotos([1, 1, 1]), dry});
  p.page.drawUndo();
  p.el.undoBtn.onclick();
  await new Promise((r) => setImmediate(r));
  assert.deepEqual(p.calls, [["api/undo", {paths: ["a.jpg", "b.jpg"], dry_run: true}]], "ticked photos by default");
  assert.equal(p.el.undoBox.hidden, false);
  assert.equal(p.el.undoQ.textContent, "Remove 32 object tags, 3 status tags and the sky labels from 3 photos? Your own tags stay.");
  assert.equal(p.el.undoGo.hidden, false);
  // Cancel: closed, nothing sent
  p.el.undoCancel.onclick();
  assert.equal(p.el.undoBox.hidden, true);
  assert.equal(p.page.pending, null);
  assert.equal(p.calls.length, 1);
});

test("undo: 'everything loaded' asks for every loaded photo; after a solve 'ticked' = the Results ticks", async () => {
  const p = undoPanel({state: {can_write: true}, photos: uPhotos([1, 1, 1]), dry});
  p.el.undoScopeAll.checked = true; p.el.undoScopeTicked.checked = false;
  await p.page.undoAsk();
  assert.deepEqual(p.calls[0][1].paths, ["a.jpg", "b.jpg", "c.jpg"]);
  const q = undoPanel({state: {can_write: true}, photos: uPhotos([1, 1, 1]), review: [{path: "c.jpg"}], toSave: ["c.jpg"], dry});
  await q.page.undoAsk();
  assert.deepEqual(q.calls[0][1].paths, ["c.jpg"]);
});

test("undo: Confirm -> the same paths, the save line says what was removed, Facet refreshes, sky labels re-read", async () => {
  const done = Object.assign({}, dry, {dry_run: false, not_removed: {yours: 2, other_writer: 0, failed: 0, no_route: 0, total: 2},
    reports: [{path: "a.jpg", changed: true, not_removed: []}, {path: "b.jpg", changed: true, not_removed: []}]});
  const p = undoPanel({state: {can_write: true}, photos: uPhotos([1, 1, 0]), dry, done});
  await p.page.undoAsk();
  await p.page.undoConfirm();
  assert.deepEqual(p.calls[1], ["api/undo", {paths: ["a.jpg", "b.jpg"]}]);
  assert.equal(p.el.saveinfo.innerHTML.includes("Removed 32 object tags, 3 status tags and the sky labels from 3 photos."), true);
  assert.match(p.el.saveinfo.innerHTML, /2 old tags written outside the add-on stay/);
  assert.match(p.el.saveinfo.innerHTML, /Save to Facet writes them again/);
  assert.deepEqual(p.refreshed, [["a.jpg", "b.jpg"]]);
  assert.deepEqual(p.sky, ["a.jpg"]);
  assert.equal(p.el.saveFacet.textContent, "Save to Facet");
  assert.equal(p.el.undoBtn.disabled, true, "nothing recorded any more for the loaded photos");
  assert.equal(p.el.undoWhy.textContent, "Nothing Astro saved is recorded for the loaded photos.");
});

test("undo: dry run finds nothing -> says so, no Confirm; an error shows, no Confirm", async () => {
  const none = Object.assign({}, dry, {photos: 0, object_tags: 0, status_tags: 0, sky_labels: 0});
  const p = undoPanel({state: {can_write: true}, photos: uPhotos([1, 1, 1]), dry: none});
  await p.page.undoAsk();
  assert.equal(p.el.undoQ.textContent, "Nothing Astro saved is recorded for the ticked photos.");
  assert.equal(p.el.undoGo.hidden, true);
  await p.page.undoConfirm();
  assert.equal(p.calls.length, 1, "Confirm without a dry-run answer sends nothing");
  const q = undoPanel({state: {can_write: true}, photos: uPhotos([1, 1, 1]), dry: new Error("a plate solve is running: try again when it ends")});
  await q.page.undoAsk();
  assert.match(q.el.undoQ.innerHTML, /a plate solve is running/);
  assert.equal(q.el.undoGo.hidden, true);
});

test("undo: a removal Facet did not answer stays undoable (Undo again)", async () => {
  const done = Object.assign({}, dry, {dry_run: false, photos: 1, object_tags: 0, status_tags: 0, sky_labels: 1,
    not_removed: {yours: 0, other_writer: 0, failed: 1, no_route: 0, total: 1},
    reports: [{path: "a.jpg", changed: true, not_removed: [{tag: "plate-solved", why: "failed"}]}]});
  const p = undoPanel({state: {can_write: true}, photos: uPhotos([1, 0, 0]), dry, done});
  await p.page.undoAsk();
  await p.page.undoConfirm();
  assert.match(p.el.saveinfo.innerHTML, /1 not removed \(Facet did not answer: Undo again\)/);
  assert.equal(p.el.undoBtn.disabled, false);
});

test("undo: the control is a quiet link below the save line, not beside Save to Facet; Help names it", () => {
  const s4 = between('<details class="step" id="s4">', "</details>");
  const save = s4.indexOf('id="saveFacet"'), info = s4.indexOf('id="saveinfo"'), undo = s4.indexOf('id="undoBtn"');
  assert.ok(save > 0 && info > save && undo > info, "undo comes after the save line");
  assert.match(s4, /<button id="undoBtn" class="link small" disabled[^>]*>Undo what Astro saved&hellip;<\/button>/);
  assert.match(s4, /the ticked photos/);
  assert.match(s4, /everything loaded/);
  const help = between('<h2 id="h-safe"', '<button id="helpBack2"');
  assert.match(help, /Undo what Astro saved/);
  assert.match(help, /object tags, the status tags and the sky labels/);
  const script = html.split("<script>").slice(-1)[0];
  assert.doesNotMatch(script, /\bconfirm\(/, "no browser confirm() in a sandboxed iframe");
});

test("sky labels step: Off line and header text (starts hidden, names the count)", () => {
  const src = between("function skyHeader", "function savedView");
  const P = new Function(src + "\nreturn {skyHeader, skyOffLine};")();
  assert.equal(P.skyHeader(false, 12), "hidden");
  assert.equal(P.skyHeader(true, 12), "shown · 12 names");
  assert.equal(P.skyHeader(true, 1), "shown · 1 name");
  assert.equal(P.skyOffLine(12), "Sky labels are hidden. Turn them on to see 12 names on this photo.");
  assert.equal(P.skyOffLine(1), "Sky labels are hidden. Turn them on to see 1 name on this photo.");
  assert.match(html, /<span id="skyOnWord"[^>]*>Off<\/span>/);       // the switch starts Off
  assert.match(html, /Only names at confidence&nbsp;&ge;/);
  assert.ok(!/Show names at confidence/.test(html), "old slider name is gone");
  assert.match(html, /let skyView = \{visible: false\}/);
});

test("B-P14: album name unknown (list in flight) -> 'Load this album', disabled; named -> enabled with the name", () => {
  const p = statusPanel();
  p.draw({facetTarget: album(6), curWhat: p.B.UNNAMED_ALBUM, curCount: null});
  assert.equal(p.el.loadFacet.textContent, "Load this album");
  assert.equal(p.el.loadFacet.disabled, true);
  assert.doesNotMatch(p.el.loadFacet.textContent, /#6/);
  p.draw({facetTarget: album(6), curWhat: "Album Night sky", curCount: 18});
  assert.equal(p.el.loadFacet.textContent, "Load Album Night sky (18 photos)");
  assert.equal(p.el.loadFacet.disabled, false);
});

test("B-P14: the load click returns before sending when the name is unknown; the page never builds an 'Album #n' label", () => {
  assert.match(html, /if \(!nm\) return;/);
  assert.doesNotMatch(html, /Album #\$\{|name: `#\$\{|"#" \+ t\.album_id/);
});

test("B-P14: after Save in add-on mode the line above the results says it is saved", () => {
  assert.match(html, /: saveClean \? t\("results\.saved_facet", \{n: savedN\}\)/);
  assert.equal(en["results.saved_facet"].other, "Saved {n} photos to Facet.");
  assert.match(html, /if \(d\.photos\) \{ saveClean = true;/);
});

test("B-P14: theme: tokens have data-theme overrides that beat prefers-color-scheme; the bridge sets the attribute", () => {
  assert.match(html, /:root\[data-theme="dark"\] \{ --bg:#14161a/);
  assert.match(html, /:root\[data-theme="light"\] \{ --bg:#fff/);
  assert.match(html, /prefers-color-scheme: dark\) \{[^}]*:root:not\(\[data-theme="light"\]\)/);
  assert.match(html, /onTheme: \(th\) => document\.documentElement\.setAttribute\("data-theme", th\)/);
});

test("B-P14: nothing in the panel scrolls sideways (wrapping rules)", () => {
  assert.match(html, /th, td \{ overflow-wrap:normal; word-break:normal;/);          // headers stay whole
  assert.match(html, /td\.fname, td\.fname \* \{ overflow-wrap:anywhere; \}/);   // only file names break anywhere
  assert.doesNotMatch(html, /th, td \{ overflow-wrap:anywhere/);
  assert.match(html, /td\.small > button\.link \{ white-space:normal;/);
  assert.match(html, /@media \(max-width: 340px\) \{\s*td\.fname \{ white-space:normal; overflow-wrap:anywhere;/);   // phone frames: the name gives
  assert.match(html, /#rule td:last-child label \{ display:block;/);                                             // Rule: label above its box
  assert.doesNotMatch(html, /max-width: 420px\) \{ td\.fname/);                                                  // the 379 px Facet panel keeps one line
});

// ---- label priority (owner 2026-12-15: "for groups give option on priority to change the order, example image 45:
// M45 or collection of stars!"; plan 2026-12-15-label-priority)
function prio() {
  const src = between("const GROUP_WORDS", "/* ---- label priority (end) */")
    + "\nreturn {prioOrder, prioMove, prioDrop, prioRender, prioHtml, prioKey, prioDrag};";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  return new Function("esc", src)(esc);
}
const DEFS = ["constellation", "planet", "catalog", "asterism", "star"].map((id) => ({id, label: id}));

test("label priority: one list (0.12.15) = today's order, each row a grip, its tick and its name; no buttons", () => {
  const P = prio(), view = {};
  assert.deepEqual(P.prioOrder(DEFS, view), ["planet", "constellation", "asterism", "catalog", "star"]);
  const h = P.prioHtml(DEFS, view);
  const names = [...h.matchAll(/<input type="checkbox" data-vg="[^"]+" checked> <span>([^<]+)<\/span>/g)].map((m) => m[1]);
  assert.deepEqual(names, ["Planets &amp; Moon", "Constellations", "Asterisms", "Messier / NGC / IC", "Stars"]);
  assert.doesNotMatch(h, /<button/);
  assert.match(h, /<li data-prio-row="star" tabindex="0" title="Drag, or use the arrow keys"><span class="grip" aria-hidden="true">/);
  assert.doesNotMatch(h, /Drag to reorder/, "the header is the fieldset legend, not in the list");
  assert.equal(en["prio.hint"], "Drag to reorder");
  assert.equal(en["prio.title"], "Label priority");
  assert.match(P.prioHtml(DEFS.slice(0, 1), view), /data-vg="constellation"/, "one group: its tick still shows");
  assert.equal(P.prioHtml([], view), "");
  // an unticked group: dimmed row (class off), unchecked tick, still a drag row
  const off = P.prioHtml(DEFS, {groups: {star: false}});
  assert.match(off, /<li data-prio-row="star" tabindex="0" title="[^"]+" class="off"><span class="grip"[^>]*>[^<]*<\/span><div class="pr"><label><input type="checkbox" data-vg="star"> <span>Stars<\/span>/);
  // default false in the payload: unticked until the view says so
  assert.match(P.prioHtml([{id: "asterism", label: "a", default: false}], {}), /class="off"/);
  // sub-lines (viewer): Stick figures under Constellations, the magnitude menu under Stars, inside their rows
  const sub = P.prioHtml(DEFS, {}, {attr: "vg", sub: (id, on) => id === "constellation" ? `<label class="sub">SF</label>` : id === "star" ? `<label class="sub">MAG${on}</label>` : ""});
  assert.match(sub, /data-prio-row="constellation"[^]*?<span>Constellations<\/span><\/label><label class="sub">SF<\/label><\/div><\/li>/);
  assert.match(sub, /<span>Stars<\/span><\/label><label class="sub">MAGtrue<\/label>/);
  // the Facet panel: data-g ticks and its own default rule (x.default)
  const fac = P.prioHtml(DEFS, {}, {attr: "g", on: (x) => x.id === "star"});
  assert.match(fac, /data-g="star" checked/);
  assert.match(fac, /<input type="checkbox" data-g="planet"> /);
});

test("label priority: a saved order is kept, unknown or repeated ids dropped, missing groups appended", () => {
  const P = prio();
  assert.deepEqual(P.prioOrder(DEFS, {order: ["star", "bogus", "star", "catalog"]}),
    ["star", "catalog", "planet", "constellation", "asterism"]);
});

test("label priority: Arrow up / down on a focused row moves the group, redraws and saves the view", () => {
  const P = prio(), view = {};
  let redrawn = 0, changed = 0;
  const onKey = P.prioKey(() => DEFS, () => view, () => redrawn++, () => changed++);
  const key = (id, k) => { let stopped = 0; onKey({key: k, preventDefault: () => stopped++,
    target: {closest: (sel) => sel === "[data-prio-row]" ? {dataset: {prioRow: id}} : null}}); return stopped; };
  assert.equal(key("star", "ArrowUp"), 1);   // Stars above Messier / NGC / IC: "the collection of stars" wins over M45
  assert.deepEqual(view.order, ["planet", "constellation", "asterism", "star", "catalog"]);
  assert.equal(redrawn, 1); assert.equal(changed, 1);
  for (let k = 0; k < 4; k++) key("star", "ArrowUp");
  assert.deepEqual(view.order, ["star", "planet", "constellation", "asterism", "catalog"]);
  assert.equal(changed, 4, "already first: nothing saved");
  key("catalog", "ArrowDown"); assert.equal(changed, 4);
  assert.equal(key("star", "Enter"), 0, "other keys pass through");
  onKey({key: "ArrowUp", target: {closest: () => null}}); assert.equal(changed, 4);
});

test("label priority: wired in the viewer and the Facet panel; the order travels in the saved view", () => {
  // one fieldset each: legend "Label priority" + "Drag to reorder"; no Groups box left
  assert.match(html, /<fieldset class="prio-fs"><legend><b data-i18n="prio\.title">Label priority<\/b> <span class="muted small" data-i18n="prio\.hint">Drag to reorder<\/span><\/legend><div id="vGroups"><\/div><div id="vPrio" class="prio"><\/div><\/fieldset>/);
  assert.match(html, /<legend><b data-i18n="prio\.title">Label priority<\/b>[^\n]*<div id="skyPrio" class="prio"><\/div><div id="skyPrioNote" class="muted small" data-i18n="prio\.facet_note">/);
  assert.doesNotMatch(html, /sky\.groups|id="skyGroups"/);
  // the viewer: a move redraws the groups and runs viewChangedLocal (autosave, Export line, labels redrawn)
  assert.match(html, /\$\("vPrio"\)\.addEventListener\("keydown", prioKey\([\s\S]*?drawGroups\(null\), viewChangedLocal\)\)/);
  assert.match(html, /prioRender\(\$\("vPrio"\), prioHtml\(defs, skyView, \{attr: "vg"/);
  assert.match(html, /\$\("vPrio"\)\.addEventListener\("change", vGroupChange\)/);
  // the panel: viewChanged (posts the view, Export line, autosave)
  assert.match(html, /\$\("skyPrio"\)\.addEventListener\("keydown", prioKey\([\s\S]*?drawSky, viewChanged\)\)/);
  assert.match(html, /prioRender\(\$\("skyPrio"\), prioHtml\(p\.groups \|\| \[\], skyView, \{attr: "g", on: \(x\) => g\[x\.id\] \?\? x\.default\}\)\)/);
  // saved per folder with the group ticks, sent to the viewer layout and to Export
  const savedView = new Function("skyView", between("function savedView()", "\nfunction postView") + "\nreturn savedView();");
  assert.deepEqual(savedView({visible: true, groups: {star: true}, order: ["star", "catalog"]}), {groups: {star: true}, order: ["star", "catalog"]});
  assert.match(html, /sky_labels: savedView\(\)/);
  assert.match(html, /return \{view: savedView\(\), lines:/);
  assert.match(html, /api\("api\/export", \{paths, view: savedView\(\)/);
  const viewChangedLocal = between("function viewChangedLocal()", "\nfunction vGroupChange");
  assert.match(viewChangedLocal, /autosave\(\)/);
  assert.match(viewChangedLocal, /drawLabels/);
});

test("label priority: drag drops a group at a new place; rows carry a grab handle (owner 2026-12-16)", () => {
  const P = prio(), view = {};
  assert.equal(P.prioDrop(DEFS, view, "star", 0), true);
  assert.deepEqual(view.order, ["star", "planet", "constellation", "asterism", "catalog"]);
  assert.equal(P.prioDrop(DEFS, view, "star", 0), false, "already there: nothing moves");
  assert.equal(P.prioDrop(DEFS, view, "planet", 99), true, "past the end: last");
  assert.deepEqual(view.order, ["star", "constellation", "asterism", "catalog", "planet"]);
  assert.equal(P.prioDrop(DEFS, view, "bogus", 0), false);
  const h = P.prioHtml(DEFS, {});
  assert.match(h, /<li data-prio-row="planet" tabindex="0" title="Drag, or use the arrow keys"><span class="grip"/);
  assert.equal(typeof P.prioDrag, "function");
});

test("label priority: drag is wired in the viewer and the Facet panel; no arrow buttons", () => {
  assert.match(html, /prioDrag\(\$\("vPrio"\)/);
  assert.match(html, /prioDrag\(\$\("skyPrio"\)/);
  assert.doesNotMatch(html, /\.prio button/);
  assert.match(html, /\.prio li \{[^}]*touch-action:none/);
});

test("label priority: a rebuild of the list (server redraw) keeps the focused row focused", () => {
  assert.match(html, /prioRender\(\$\("vPrio"\), prioHtml\(/);
  assert.match(html, /prioRender\(\$\("skyPrio"\), prioHtml\(/);
  assert.doesNotMatch(html, /\$\("(vPrio|skyPrio)"\)\.innerHTML =/);
  assert.match(html, /row\.dataset\.prioRow/);   // the row, or a tick inside it, keeps the focus
});

// ---- one list, panel, info box, solver notes, Solve again (0.12.15, plan 2026-12-18-viewer-panel). Owner 2026-12-18:
// "combine groups and priority into one group, able to click and pick priority ... let the side panel disappear",
// "also overlay location/time/plate and so on, during viewing" / "[let it hide] too", "debug notes go the side panel
// too. can call it solver notes", "also able to resolve a single photo"
function dragList(ids) {   // a fake <ol> of rows 20 px tall, for prioDrag
  const handlers = {};
  const ol = {rows: [], querySelectorAll: () => ol.rows.slice(),
    insertBefore(n, ref) { ol.rows.splice(ol.rows.indexOf(n), 1); const k = ref ? ol.rows.indexOf(ref) : -1; if (k < 0) ol.rows.push(n); else ol.rows.splice(k, 0, n); }};
  for (const id of ids) {
    const li = {dataset: {prioRow: id}, parentNode: ol, cls: new Set(), classList: {add: (c) => li.cls.add(c), remove: (c) => li.cls.delete(c)},
      getBoundingClientRect: () => { const k = ol.rows.indexOf(li); return {top: k * 20, bottom: k * 20 + 20, height: 20}; }};
    li.closest = (sel) => sel === "[data-prio-row]" ? li : null;
    ol.rows.push(li);
  }
  const box = {addEventListener: (n, h) => { handlers[n] = h; }};
  const row = (id) => ol.rows.find((r) => r.dataset.prioRow === id);
  // a target inside a row: the grip (no control) or a control (tick, menu, label)
  const at = (id, control) => ({closest: (sel) => sel === "[data-prio-row]" ? row(id) : control && /input|select|label/.test(sel) ? {} : null});
  return {box, handlers, ol, row, at};
}

test("one list: a tick, menu or name toggles (no drag); the grip drags and reorders; unticked rows still drag", () => {
  const P = prio(), view = {}, L = dragList(["planet", "constellation", "asterism", "catalog", "star"]);
  let redrawn = 0, changed = 0;
  P.prioDrag(L.box, () => DEFS, () => view, () => redrawn++, () => changed++);
  let stopped = 0;
  L.handlers.pointerdown({target: L.at("star", true), button: 0, pointerId: 1, preventDefault: () => stopped++});
  assert.equal(stopped, 0, "pointerdown on a tick is left to the browser (it toggles)");
  assert.equal(L.row("star").cls.size, 0);
  L.handlers.pointermove({pointerId: 1, clientY: 5});
  L.handlers.pointerup({type: "pointerup", pointerId: 1});
  assert.equal(redrawn + changed, 0, "no drag ran");
  assert.equal(view.order, undefined);
  // the grip: Stars dragged above Messier / NGC / IC ("the collection of stars" wins over M45)
  L.handlers.pointerdown({target: L.at("star", false), button: 0, pointerId: 2, preventDefault: () => stopped++});
  assert.equal(stopped, 1); assert.ok(L.row("star").cls.has("dragging"));
  L.handlers.pointermove({pointerId: 2, clientY: 62});   // over row 3 (catalog), upper half: before it
  L.handlers.pointerup({type: "pointerup", pointerId: 2});
  assert.deepEqual(view.order, ["planet", "constellation", "asterism", "star", "catalog"]);
  assert.equal(changed, 1); assert.equal(redrawn, 1);
  assert.match(html, /closest\("button, input, select, label, option"\)/);
});

test("one list: Arrow keys on a row or its tick move it; the magnitude menu keeps its arrows", () => {
  const P = prio(), view = {};
  let changed = 0;
  const onKey = P.prioKey(() => DEFS, () => view, () => {}, () => changed++);
  const li = {dataset: {prioRow: "star"}};
  onKey({key: "ArrowUp", preventDefault() {}, target: {tagName: "SELECT", closest: () => li}});
  assert.equal(changed, 0, "a select keeps ArrowUp");
  onKey({key: "ArrowUp", preventDefault() {}, target: {tagName: "INPUT", closest: () => li}});
  assert.equal(changed, 1, "on the tick: the row moves");
  assert.deepEqual(view.order, ["planet", "constellation", "asterism", "star", "catalog"]);
});

test("one list: ticking a group saves skyView.groups, dims its row and redraws (viewer)", () => {
  const src = between("function vGroupChange(e)", "$(\"vGroups\").addEventListener(\"change\", vGroupChange)") + "\nreturn vGroupChange;";
  const skyView = {groups: {planet: true}}, ex = {exLines: {checked: true}};
  let changed = 0;
  const mag = {disabled: false};
  const $ = (id) => id === "vPrio" ? {querySelector: (q) => q === "#vStarMag" ? mag : null} : ex[id];
  const f = new Function("$", "skyView", "viewChangedLocal", src)($, skyView, () => changed++);
  const li = {on: true, classList: {toggle: (c, v) => { if (c === "off") li.on = !v; }}};
  f({target: {id: "", checked: false, dataset: {vg: "star"}, closest: () => li}});
  assert.deepEqual(skyView.groups, {planet: true, star: false});
  assert.equal(li.on, false, "row dimmed"); assert.equal(mag.disabled, true); assert.equal(changed, 1);
  f({target: {id: "vLines", checked: false, dataset: {}}});
  assert.equal(ex.exLines.checked, false); assert.equal(changed, 2);
  f({target: {id: "vStarMag", value: "3", dataset: {}}});
  assert.equal(skyView.star_mag, 3); assert.equal(changed, 3);
  // the savedView sent to the viewer layout and Export carries the ticks (unchanged rule)
  assert.match(html, /return \{view: savedView\(\), lines:/);
});

function panelPage(stored, narrow) {
  const store = Object.assign({}, stored || {}), els = {};
  const cls = new Set();
  els.vGrid = {classList: {toggle: (c, v) => { if (v) cls.add(c); else cls.delete(c); }, contains: (c) => cls.has(c)}};
  els.vPanelBtn = {textContent: "", attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }};
  els.vMin = {innerHTML: "", title: "", attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }};
  els.vTabs = {attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }};
  els.vInfoOn = {checked: true};
  els.vInfo = {innerHTML: "", hidden: true};
  els.vPlate = {textContent: ""}; els.vPlateRow = {hidden: true};
  const $ = (id) => els[id];
  const localStorage = {getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = v; }};
  const W = require(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "i18n.js"));
  const window = {AstroI18n: W, matchMedia: (q) => ({matches: !!narrow && /max-width: (560|760)px/.test(q)})};
  globalThis.self = globalThis.self || globalThis;
  const prevLS = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  Object.defineProperty(globalThis, "localStorage", {value: localStorage, configurable: true, writable: true});
  void prevLS;
  const src = between("const VIEW_KEYS", "$(\"vInfoOn\").addEventListener") + "\nreturn {viewPref, setPanel, panelOn, setInfo, drawInfo, infoLines, plateAcc, whenText, raDm: raHm, decDm, get vSeq() { return vSeq; },"
    + " toggleInfo: typeof toggleInfo === \"function\" ? toggleInfo : null, fold() { infoFolded = !infoFold(); drawInfo(); }};";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const shutter = (s) => s >= 1 ? `${+s.toFixed(1)} s` : `1/${Math.round(1 / s)} s`;
  let drawn = 0;
  const P = new Function("$", "CAN_STORE", "window", "viewerOn", "drawLabels", "esc", "shutter", "folders",
    "let vSeq = 0;\n" + src)($, true, window, () => true, () => drawn++, esc, shutter, {"/n": {site: {name: "Home field", lat: 34.71, lon: -118.98}}});
  return {P, els, store, drawn: () => drawn};
}

test("minimize panel (0.12.17): the class goes on the grid, header button and chevron flip, labels redraw, remembered", () => {
  // owner 2026-12-18 "missed minimize side bar when viewing": the chevron on the panel, the header button and P share
  // one state; minimized = a 28 px strip (chevron + tab letters), not gone
  const {P, els, store, drawn} = panelPage();
  assert.equal(P.viewPref("panel", true), true, "default: shown");
  P.setPanel(false);
  assert.equal(P.panelOn(), false); assert.equal(els.vPanelBtn.textContent, "Expand panel");
  assert.equal(els.vPanelBtn.attrs["aria-expanded"], "false");
  assert.equal(els.vMin.innerHTML, "&laquo;"); assert.equal(els.vMin.title, "Expand panel (P)"); assert.equal(els.vMin.attrs["aria-expanded"], "false"); assert.equal(els.vTabs.attrs["aria-orientation"], "vertical", "the strip");
  assert.equal(store["astro-id.viewer.panel"], "off"); assert.equal(drawn(), 1, "labels laid out for the new width");
  P.setPanel(true);
  assert.equal(els.vPanelBtn.textContent, "Minimize panel"); assert.equal(store["astro-id.viewer.panel"], "on");
  assert.equal(els.vMin.innerHTML, "&raquo;"); assert.equal(els.vMin.title, "Minimize panel (P)"); assert.equal(els.vMin.attrs["aria-label"], "Minimize panel (P)");
  assert.equal(drawn(), 2); assert.equal(els.vTabs.attrs["aria-orientation"], "horizontal");
  assert.equal(panelPage({"astro-id.viewer.panel": "off"}).P.viewPref("panel", true), false, "a reload reads it back");
  assert.match(html, /\.viewer\.vmini \{ grid-template-columns:minmax\(0, 1fr\) 28px; \}/);
  assert.match(html, /\.viewer\.vmini \.vpanes \{ display:none; \}/);
  assert.match(html, /\$\("vPanelBtn"\)\.onclick = \$\("vMin"\)\.onclick = \(\) => setPanel\(!panelOn\(\)\);/);
  assert.doesNotMatch(html, /nopanel/);
  assert.match(html, /setPanel\(viewPref\("panel", true\), false\); setInfo\(viewPref\("info", true\), false\);/);
  assert.match(html, /<span class="key">P<\/span> <span data-i18n="viewer\.key_panel">panel<\/span>/);
});

test("info box: lines from a saved calibration, its debug tiers and the photo; remembered; I toggles it", () => {
  const {P, els, store} = panelPage();
  const c = {center_ra_deg: 56.75, center_dec_deg: 24.1167, fov_deg: [20.5, 13.7], solve_trust: "trustworthy", stars: 120, rms_px: 0.61,
             true_time: "2026-11-21T21:03:00-08:00", time_source: "exif",
             steps: [{stage: "site", data: {site_set: true, lat: 34.71, lon: -118.98}}]};
  const lines = P.infoLines({focal_mm: 24, f: 2.8, iso: 3200, exposure_s: 15}, c, null, [{name: "Home field", lat: 34.71, lon: -118.98}]);
  assert.deepEqual(lines, [["time", "2026-11-21 21:03 UTC-08:00 · from the photo"], ["site", "Home field"],
    ["plate", "RA 3h 47m · Dec +24° 07′ · 20.5° × 13.7°"], ["check", "Plate accuracy good: 120 stars, fit 0.61 px"], ["camera", "24 mm · f/2.8 · ISO 3200 · 15 s"]]);
  // no time of its own: the time used comes from the debug tiers; no site; weak match; nothing about the camera
  const D = {fine_details: {time: {time_used: "2026-12-18T05:00:00+00:00", time_source: "clock"}}, what_happened: {solve_trust: "weak_but_checked"}};
  const le = P.infoLines({}, {true_time: "2026-08-12T23:00:00-07:00", time_source: "exif", edit_time: true, steps: []}, null, []);
  assert.match(le[0][1], /when the file was last changed$/);
  const l2 = P.infoLines({}, {time_source: "config", center_ra_deg: 0, center_dec_deg: -5.39, fov_deg: 1.2,
    steps: [{stage: "site", data: {site_set: false}}]}, D, []);
  assert.deepEqual(l2, [["time", "2026-12-18 05:00 UTC · assumed: this computer's clock"], ["site", "no site set"],
    ["plate", "RA 0h 00m · Dec -5° 23′ · 1.2°"], ["check", "Plate accuracy weak but checked"]]);
  assert.equal(P.plateAcc({solve_trust: "weak_but_checked", stars: 15, rms_px: 2.88}, null), "weak but checked: 15 stars, fit 2.88 px");
  assert.deepEqual(P.infoLines({}, {steps: [{stage: "site", data: {site_set: true, lat: 1.234, lon: 5.678}}]}, null, []), [["site", "1.23, 5.68"]]);
  assert.deepEqual(P.infoLines(null, null, null, []), [], "unknown: no lines");
  for (const [src, word] of [["config", "photo + folder offset"], ["sky", "dated from the planets"], ["facet", "set for this photo"]])
    assert.match(P.infoLines({}, {true_time: "2026-01-02T03:04:05Z", time_source: src}, null, [])[0][1], new RegExp(word.replace("+", "\\+")));
  // drawn into #vInfo (escaped), hidden when off or empty, remembered
  P.drawInfo({focal_mm: 24}, c, null);
  assert.equal(els.vInfo.hidden, false); assert.match(els.vInfo.innerHTML, /<div data-info="site">Home field<\/div>/);
  // the side panel's top line says the same Plate accuracy
  assert.equal(els.vPlate.textContent, "good: 120 stars, fit 0.61 px"); assert.equal(els.vPlateRow.hidden, false);
  P.setInfo(false);
  assert.equal(els.vInfo.hidden, true); assert.equal(store["astro-id.viewer.info"], "off");
  P.setInfo(true);
  assert.equal(els.vInfo.hidden, false); assert.equal(store["astro-id.viewer.info"], "on");
  // on the photo, not in the SVG: Export never draws it
  assert.match(html, /<svg id="vSvg" aria-hidden="true"><\/svg><\/div>\s*<div id="vInfo" class="vinfo" hidden><\/div>/);
  assert.match(html, /<input type="checkbox" id="vInfoOn" checked> <span data-i18n="viewer\.info_on">Info on photo<\/span>/);
});

test("#29: the info box folds to an Info chip on the photo, folded by default on a phone; a tap toggles it", () => {
  const c = {steps: [{stage: "site", data: {site_set: true, lat: 34.71, lon: -118.98}}], center_ra_deg: 1, center_dec_deg: 2};
  const wide = panelPage({}, false);
  wide.P.drawInfo({focal_mm: 24}, c, null);
  assert.equal(wide.els.vInfo.className, "vinfo", "a wide page: open");
  assert.match(wide.els.vInfo.innerHTML, /^<button type="button" class="vfold" data-infofold aria-expanded="true" title="Fold the info box"/);
  const ph = panelPage({}, true);
  ph.P.drawInfo({focal_mm: 24}, c, null);
  assert.equal(ph.els.vInfo.className, "vinfo folded", "390 px: folded, before: the lines over the labels");
  assert.equal(ph.els.vInfo.hidden, false, "the chip stays on the photo");
  assert.match(ph.els.vInfo.innerHTML, /aria-expanded="false" title="Show the info box" aria-label="Show the info box">Info<\/button>/);
  // the tap: the one handler after the vInfoOn one
  const tap = between('$("vInfo").addEventListener("click", (e) => {', "\n");
  assert.match(tap, /if \(e\.target\.closest\("\[data-infofold\]"\)\) \{ infoFolded = !infoFold\(\); drawInfo\(\); \}/);
  // CSS: folded shows the chip only; the button is the one part that takes a tap (the box lets taps through)
  assert.match(html, /\.vinfo\.folded div \{ display:none; \}/);
  assert.match(html, /\.vinfo \.vfold \{ pointer-events:auto;/);
  assert.match(html, /pointer-events:none; z-index:1; \}/);
});

test("#38: I and the Info on photo tick bring a folded box back open; on a phone the page still starts folded", () => {
  // 0.17.3 owner "the 'I' for info does not work": after the box's own button (#29) folded it, I and the tick only hid
  // and showed the Info chip; the lines never came back (first bad 00926a6, last good d290b77)
  const c = {steps: [{stage: "site", data: {site_set: true, lat: 34.71, lon: -118.98}}], center_ra_deg: 1, center_dec_deg: 2};
  const lines = (els) => (els.vInfo.innerHTML.match(/<div data-info=/g) || []).length;
  const wide = panelPage({}, false), W = wide.P, we = wide.els;
  W.drawInfo({focal_mm: 24}, c, null);
  W.fold(); assert.equal(we.vInfo.className, "vinfo folded", "the box button folded it");
  assert.equal(typeof W.toggleInfo, "function", "the I key has one function");
  W.toggleInfo();   // I on the chip: the lines come back, not "off"
  assert.equal(we.vInfo.className, "vinfo"); assert.equal(we.vInfo.hidden, false); assert.equal(we.vInfoOn.checked, true);
  assert.ok(lines(wide.els) >= 2);
  W.toggleInfo(); assert.equal(we.vInfo.hidden, true, "I on the open box hides it"); assert.equal(wide.store["astro-id.viewer.info"], "off");
  W.toggleInfo(); assert.equal(we.vInfo.hidden, false); assert.equal(we.vInfo.className, "vinfo", "and shows it open again");
  // the tick: on = the lines, also after a fold
  W.fold(); W.setInfo(false); W.setInfo(true);
  assert.equal(we.vInfo.className, "vinfo", "the tick turned on: open, not the chip"); assert.equal(we.vInfo.hidden, false);
  // a phone: the page's start (keep false) keeps the #29 default fold; I opens it
  const ph = panelPage({}, true);
  ph.P.setInfo(true, false); ph.P.drawInfo({focal_mm: 24}, c, null);
  assert.equal(ph.els.vInfo.className, "vinfo folded", "390 px starts folded (#29)");
  ph.P.toggleInfo(); assert.equal(ph.els.vInfo.className, "vinfo"); assert.equal(ph.els.vInfo.hidden, false);
  assert.match(html, /if \(!typing && \(e\.key === "i" \|\| e\.key === "I"\)\) \{ e\.preventDefault\(\); toggleInfo\(\); return; \}/);
});

test("#38: viewer zoom: about the pointer, clamped to the frame, never below fit; pan stays inside", () => {
  const Z = new Function(between("const ZMAX", "function setZoom(") + "\nreturn {ZMAX, zClamp, zoomAt, panBy};")();
  const fit = {s: 1, x: 0, y: 0};
  const z2 = Z.zoomAt(fit, 2, 100, 50, 800, 500);   // the point under the pointer stays put: (100 - x) / s = 100
  assert.deepEqual(z2, {s: 2, x: -100, y: -50});
  assert.deepEqual(Z.zoomAt(z2, 0.25, 400, 250, 800, 500), fit, "never smaller than the fit");
  assert.equal(Z.zoomAt(fit, 100, 0, 0, 800, 500).s, Z.ZMAX, "at most ZMAX");
  const corner = Z.zoomAt(fit, 2, 800, 500, 800, 500);
  assert.deepEqual(corner, {s: 2, x: -800, y: -500}, "the bottom-right corner stays in the frame");
  assert.deepEqual(Z.panBy(z2, 500, 500, 800, 500), {s: 2, x: 0, y: 0}, "no gap at the top-left");
  assert.deepEqual(Z.panBy(z2, -5000, -5000, 800, 500), {s: 2, x: -800, y: -500}, "no gap at the bottom-right");
  assert.deepEqual(Z.panBy(fit, 30, 30, 800, 500), fit, "fitted: nothing to pan");
  // the page: photo and labels in one layer, the box, arrows and buttons outside it; the controls wired
  assert.match(html, /<div class="ph" id="vPh"><div class="vz" id="vZoom"><img id="vImg" alt="" draggable="false"><svg id="vSvg" aria-hidden="true"><\/svg><\/div>/);
  assert.match(html, /id="vZoomIn"[^>]*>\+<\/button>/); assert.match(html, /id="vZoomOut"/); assert.match(html, /id="vZoomFit"/);
  assert.match(html, /\$\("vPh"\)\.addEventListener\("wheel", [\s\S]*?\{passive: false\}\);/);
  assert.match(html, /\$\("vPh"\)\.addEventListener\("dblclick"/);
  assert.match(html, /\.ph\.zoomed \{[^}]*touch-action:none/);
});

test("viewer keys: P hides the panel, I the info box, also on a tick; never while typing in a text box", () => {
  const src = between("document.addEventListener(\"keydown\", (e) => {\n  if (!viewerOn()", "\nfunction vImage(") ;
  let handler = null, panel = 0, info = 0, moved = 0;
  const zooms = [];
  const document = {addEventListener: (n, h) => { handler = h; }};
  const els = {help: {hidden: true}, vInfoOn: {checked: true}};
  new Function("document", "viewerOn", "$", "closeViewer", "go", "setPanel", "panelOn", "toggleInfo", "zoomBy", "zoomReset", "ZSTEP", src)(document, () => true,
    (id) => els[id], () => {}, () => moved++, () => panel++, () => true, () => info++, (f) => zooms.push(f), () => zooms.push("fit"), 1.5);
  const key = (k, target) => { let stop = 0; handler({key: k, target: target || {tagName: "BODY"}, preventDefault: () => stop++}); return stop; };
  assert.equal(key("p"), 1); assert.equal(panel, 1);
  assert.equal(key("I"), 1); assert.equal(info, 1);
  key("p", {tagName: "INPUT", type: "checkbox"}); assert.equal(panel, 2, "a focused tick: P still works");
  key("p", {tagName: "INPUT", type: "text"}); key("i", {tagName: "TEXTAREA"}); key("p", {tagName: "DIV", isContentEditable: true});
  assert.equal(panel, 2); assert.equal(info, 1);
  key("ArrowRight"); assert.equal(moved, 1);
  // #38: + / = zoom in, - / _ out, 0 fits; never while typing; Ctrl + / - stay the browser's
  for (const k of ["+", "=", "-", "_", "0"]) assert.equal(key(k), 1, k);
  assert.deepEqual(zooms, [1.5, 1.5, 1 / 1.5, 1 / 1.5, "fit"]);
  key("+", {tagName: "INPUT", type: "text"}); key("0", {tagName: "TEXTAREA"});
  handler({key: "+", ctrlKey: true, target: {tagName: "BODY"}, preventDefault() {}});
  assert.equal(zooms.length, 5, "typing or Ctrl: no photo zoom");
  key("+", {tagName: "INPUT", type: "range"}); assert.equal(zooms.length, 6, "on the slider + still zooms");
});

test("solver notes (0.12.17): the Notes tab holds Solver notes; the header link expands the panel and selects the tab", () => {
  const side = html.slice(html.indexOf('<div class="side" id="vSide">'), html.indexOf('<details class="step" id="s1">'));
  const pane = (id) => side.slice(side.indexOf(`id="vp-${id}"`), side.indexOf("</div>\n        <div role=\"tabpanel\"", side.indexOf(`id="vp-${id}"`) + 1));
  assert.match(pane("notes"), /<div id="vCal" class="small" hidden><div id="vCalBody"><\/div>/);
  assert.match(pane("notes"), /id="vCalNone" data-i18n="vnotes\.none"/);
  // owner 2026-12-18 order in the Labels tab: Plate accuracy, the confidence slider, the toggles, Label priority, the legend
  const at = (x) => { const k = side.indexOf(x); assert.ok(k >= 0, x); return k; };
  const order = ['id="vp-labels"', 'id="vPlateRow"', 'id="vScore"', 'id="vScores"', 'id="vInfoOn"', 'class="prio-fs"', 'class="lg small"', 'id="vp-location"',
    'id="vp-time"', 'id="vp-plate"', 'id="vCalResolve"', 'id="vp-export"', 'id="vp-notes"', 'id="vCal"'].map(at);
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
  assert.match(side, /<b data-i18n="info\.plate_acc">Plate accuracy<\/b>/);
  assert.match(side, /title="confidence = how visible the object is in this photo" data-i18n-title="viewer\.conf_tip"><span data-i18n="viewer\.show_conf">Show names with confidence&nbsp;&ge;<\/span>/);
  assert.match(side, /data-i18n="viewer\.copy_debug">Copy solver notes</);
  assert.equal(en["viewer.debug"], "Solver notes"); assert.equal(en["viewer.copy_debug"], "Copy solver notes");
  const btn = between("$(\"vDebugBtn\").onclick = () => {", "};");
  assert.match(btn, /if \(!panelOn\(\)\) setPanel\(true\);\s*setTab\("notes"\);/);
});

test("Solve again (0.12.15): one photo through api/solve with the folder's settings; busy and result lines", () => {
  // gui-tester 2026-12-18: the redraw after the run wiped the result line; it stays while that photo is shown
  assert.match(html, /if \(!resolving && resolveSaid !== p\.path\) \{ resolveSaid = null; drawResolve\(""\); \}/);
  const src = between("let resolving = null, resolveSaid = null;", "$(\"vResolve\").onclick") + "\nreturn {resolveOne, resolveEnded, drawResolve, get resolving() { return resolving; }};";
  const els = {};
  const $ = (id) => (els[id] = els[id] || {disabled: false, hidden: false, innerHTML: "", textContent: "", style: {}, dataset: {}});
  const calls = [], rowState = new Map();
  // #35: the photo on screen was solved before (its row), so the words say "again"
  const photos = [{path: "/n/07.jpg"}], rowInfo = () => ({status: "solved", saved: true});
  let polled = 0, shown = 0;
  const esc = (s) => String(s ?? "");
  const env = {after: 5, nDone: 0, nTotal: 0, solveOrder: [], finished: null};
  const R = new Function("$", "esc", "viewerOn", "vPath", "opts", "currentRule", "api", "saveSetup", "saveTimer", "startRows", "showProgress",
    "solvePoller", "rowState", "showViewerPhoto", "env", "photos", "vIdx", "rowInfo",
    "let after, nDone, nTotal, solveOrder, finished;\n" + src)($, esc, () => true, () => "/n/07.jpg",
    () => ({paths: ["/n/02.jpg", "/n/07.jpg"], offset: "+00m", solve_mode: "full"}), () => ({rule: 1}),
    async (path, body) => { calls.push([path, body]); return {started: 1}; }, async () => {}, 0, (p) => calls.push(["rows", p]), () => {},
    {start: () => polled++}, rowState, () => shown++, env, photos, 0, rowInfo);
  return R.resolveOne().then(() => {
    const [path, body] = calls.find((c) => c[0] === "api/solve");
    assert.equal(path, "api/solve");
    assert.deepEqual(body.paths, ["/n/07.jpg"], "only the photo on screen");
    assert.equal(body.offset, "+00m"); assert.equal(body.solve_mode, "full"); assert.deepEqual(body.cull, {rule: 1});
    assert.equal(polled, 1); assert.equal(els.solve.disabled, true);
    assert.equal(R.resolving, "/n/07.jpg");
    assert.match(els.vResolveSt.innerHTML, /Solving this photo again/);
    assert.equal(els.vResolve.disabled, true, "busy: both buttons off");
    rowState.set("/n/07.jpg", {state: "done", saved: true, row: {status: "solved", sky: {names: 9}}});
    els.solve.disabled = false;
    R.resolveEnded({done: {}});
    assert.equal(R.resolving, null);
    // #20: one count only, the viewer's "N names at S+" line; the result line carries no second count at another cut
    assert.match(els.vResolveSt.innerHTML, /Solved again and saved\.$/);
    assert.doesNotMatch(els.vResolveSt.innerHTML, /\d+ names?|at the cut/);
    assert.match(els.vNote.innerHTML, /Solved again and saved/, "said under the photo too (the notes may be folded)");
    assert.equal(els.vResolve.disabled, false); assert.equal(shown, 1, "the viewer redraws labels, box and notes");
  });
});

// ---- step 2 time table (owner 2026-12-16: "three ways: the camera time stamp, user correction and then your fine
// tune. either use offset, absolute time but not both! or create a little table showing all items") ---
const B = require(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "bridge.js"));
function clockPanel(opts) {
  opts = opts || {};
  const el = {}, handlers = {};
  const $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", innerHTML: "", value: "", title: "", disabled: false, checked: false,
    addEventListener(n, h) { handlers[id + ":" + n] = h; }, dispatchEvent(ev) { const h = handlers[id + ":" + ev.type]; if (h) h(ev); }});
  const radios = ["real", "offset"].map((v) => ({value: v, addEventListener(n, h) { handlers["mode:" + v] = h; }}));
  const document = {querySelectorAll: (sel) => sel === 'input[name="corrMode"]' ? radios : []};
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const src = between("function drawAuto()", '$("preview").onclick');
  const saves = [];
  const mk = new Function("$", "B", "esc", "document", "Event", "base", "S",
    "let photos = S.photos, timeFit = S.timeFit || null, goodOffset = S.goodOffset || null, LOCAL = S.LOCAL, corrMode = 'real', timeSet = false;\n"
    + "const drawTime = () => drawClock(), autosave = () => S.saves.push($('offset').value), localNow = () => '2026-12-16T20:00';\n" + src
    + "\nreturn {drawClock, drawAuto, setCorrMode, set timeFit(x) { timeFit = x; }, get mode() { return corrMode; }};");
  const page = mk($, B, esc, document, class { constructor(type) { this.type = type; } }, (p) => String(p).split("/").pop(),
    {photos: opts.photos || [], timeFit: opts.timeFit, goodOffset: opts.goodOffset, LOCAL: opts.LOCAL !== false, saves});
  // what the page's #offset change listener does that matters here: redraw
  $("offset").addEventListener("change", () => page.drawClock());
  return {page, el, handlers, saves, $};
}
const ref2 = [{path: "D:/n/b.jpg", date_taken: "2019:11:06 21:40:00"}, {path: "D:/n/a.jpg", date_taken: "2019:11:06 21:03:27"},
              {path: "D:/n/c.jpg", date_taken: "2019:11:06 20:00:00", date_manually_set: true}, {path: "D:/n/d.jpg"}];

test("time table: the reference photo is the first by camera time (a Facet date set by hand is not one)", () => {
  const c = clockPanel({photos: ref2});
  c.page.drawClock();
  assert.equal(c.el.clkCamera.textContent, "2019-11-06 21:03");
  assert.match(c.el.clkRef.innerHTML, /<b>a\.jpg<\/b>, the first by camera time/);
  assert.equal(c.el.clkUsed.innerHTML, "<b>2019-11-06 21:03</b>", "no correction: the camera's time is used");
  const n = clockPanel({photos: [{path: "D:/n/x.jpg"}]});
  n.page.drawClock();
  assert.equal(n.el.clkCamera.textContent, "no time in the photo");
  assert.equal(n.el.modeReal.disabled, true, "no camera time: only Offset");
  assert.equal(n.el.realTime.hidden, true); assert.equal(n.el.offset.hidden, false);
});

test("time table: one editable field; switching mode keeps one, the other shown read-only", () => {
  const c = clockPanel({photos: ref2});
  c.el.offset.value = "+2559d11h08m";
  c.page.drawClock();
  assert.equal(c.page.mode, "real", "Real time is the default");
  assert.equal(c.el.realTime.hidden, false); assert.equal(c.el.offset.hidden, true);
  assert.equal(c.el.realTime.value, "2026-11-09T08:11");
  assert.equal(c.el.corrOther.textContent, "= offset +2559d11h08m");
  c.handlers["mode:offset"]();
  assert.equal(c.el.realTime.hidden, true); assert.equal(c.el.offset.hidden, false);
  assert.equal(c.el.modeOffset.checked, true); assert.equal(c.el.modeReal.checked, false);
  assert.equal(c.el.corrOther.textContent, "= real time 2026-11-09 08:11");
  assert.equal(c.el.offset.value, "+2559d11h08m", "switching changes nothing saved");
  c.handlers["mode:real"]();
  assert.equal(c.el.realTime.hidden, false); assert.equal(c.el.offset.hidden, true);
});

test("time table: real time -> offset (days, negatives, empty = camera right) through #offset's change path", () => {
  const c = clockPanel({photos: ref2});
  c.page.drawClock();
  c.el.realTime.value = "2026-11-09T08:11";
  c.handlers["realTime:change"]();
  assert.equal(c.el.offset.value, "+2559d11h08m");
  assert.equal(c.el.clkUsed.innerHTML, "<b>2026-11-09 08:11</b>");
  c.el.realTime.value = "2019-11-06T19:58";
  c.handlers["realTime:change"]();
  assert.equal(c.el.offset.value, "-1h05m");
  c.el.realTime.value = "2019-11-06T21:03";
  c.handlers["realTime:change"]();
  assert.equal(c.el.offset.value, "", "standalone: zero is the empty box (camera right)");
  c.el.realTime.value = "";
  c.handlers["realTime:change"]();
  assert.equal(c.el.offset.value, "");
  assert.equal(c.el.realTime.value, "2019-11-06T21:03", "an emptied box shows the camera's time again");
  const f = clockPanel({photos: ref2, LOCAL: false});
  f.page.drawClock(); f.el.realTime.value = "2019-11-06T21:03"; f.handlers["realTime:change"]();
  assert.equal(f.el.offset.value, "+00m", "Facet mode: a typed real time equal to the camera's is a set zero");
  assert.equal(B.offsetFromReal("2026:01:02 00:10:00", "2026-01-01T23:05"), "-1h05m");
  assert.equal(B.offsetFromReal("2026:01:01 00:00:00", "2025-12-30T00:00"), "-2d0h00m");
  assert.equal(B.offsetFromReal("bad", "2026-01-01T00:00"), null);
});

test("time table: offset -> real time", () => {
  assert.equal(B.realFromOffset("2019:11:06 21:03:27", "+2559d11h08m"), "2026-11-09T08:11");
  assert.equal(B.realFromOffset("2026-01-01T00:30:00", "-1h30m"), "2025-12-31T23:00");
  assert.equal(B.realFromOffset("2026:03:08 01:30:00", "+1h"), "2026-03-08T02:30", "no timezone: no DST jump");
  assert.equal(B.realFromOffset("2026:01:01 00:00:00", ""), "2026-01-01T00:00");
  assert.equal(B.realFromOffset("2026:01:01 00:00:00", "nonsense"), null);
  const c = clockPanel({photos: ref2});
  c.page.setCorrMode("offset");
  c.el.offset.value = "-2d0h05m";
  c.el.offset.dispatchEvent({type: "change"});
  assert.equal(c.el.corrOther.textContent, "= real time 2019-11-04 20:58");
  assert.equal(c.el.clkUsed.innerHTML, "<b>2019-11-04 20:58</b>");
});

// owner 2026-12-18 (sky tests, 06): "this makes no sense again: '0 min ±117, from Jupiter on 1 photo That matches your
// correction. Applied and saved. Plate solve again ...'" -- four cases, units always, the photo named when one
test("time table Auto row: none yet / too loose / agrees / refine, and Use says exactly what it changed", () => {
  const moon = {frames: 4, offset: "+2559d11h11m", delta_min: 3, spread_min: 1.6, tolerance_min: 4, pinned_by: "the Moon",
                files: ["a.jpg", "b.jpg", "e.jpg", "f.jpg"], sky_below: 0};
  // 1. none yet
  const c0 = clockPanel({photos: ref2, timeFit: null});
  c0.page.drawAuto();
  assert.equal(c0.el.autoInfo.textContent, "none yet: needs the Moon or a bright planet on its disc in a solved photo");
  assert.equal(c0.el.autoRow.hidden, true);
  // 2. too loose: Jupiter on one photo, ±117 min against a 15 min tolerance (the owner's 06)
  const jup = {frames: 1, offset: "-9h41m", delta_min: 0, spread_min: 117, tolerance_min: 119, pinned_by: "Jupiter",
               files: ["06-hyades-pleiades.jpg"], sky_below: 0};
  const c1 = clockPanel({photos: ref2, timeFit: jup});
  c1.$("offset").value = "-9h41m"; c1.$("tol").value = "15";
  c1.page.drawAuto();
  assert.equal(c1.el.autoInfo.innerHTML, "Jupiter on 06-hyades-pleiades.jpg agrees within ±2 h: too loose to refine your time.");
  assert.equal(c1.el.autoRow.hidden, true, "no Use");
  c1.$("offset").value = "-7h00m"; c1.page.drawAuto();
  assert.equal(c1.el.autoInfo.innerHTML, "Jupiter on 06-hyades-pleiades.jpg puts the clock -2h41m off, within ±2 h: too loose to refine your time.");
  assert.equal(c1.el.autoRow.hidden, true);
  // 3. agrees: same offset, not tighter than the folder's tolerance
  const c2 = clockPanel({photos: ref2, timeFit: moon});
  c2.$("offset").value = "+2559d11h11m"; c2.$("tol").value = "4";
  c2.page.drawAuto();
  assert.equal(c2.el.autoInfo.innerHTML, "The sky agrees with your time (the Moon on 4 photos).");
  assert.equal(c2.el.autoRow.hidden, true, "no Use, no applied words");
  assert.doesNotMatch(c2.el.autoInfo.innerHTML, /Applied|saved/);
  // 4. refine: the sky moves the offset 3 min and tightens 15 -> 4; Use says both, then to solve again
  const c3 = clockPanel({photos: ref2, timeFit: moon});
  c3.$("offset").value = "+2559d11h08m"; c3.$("tol").value = "15";
  c3.page.drawAuto();
  assert.equal(c3.el.autoInfo.innerHTML, "+3 min ±2 min, from the Moon on 4 photos");
  assert.equal(c3.el.autoRow.hidden, false);
  assert.equal(c3.el.autoInfo.title, "a.jpg, b.jpg, e.jpg, f.jpg");
  c3.el.autoApply.onclick();
  assert.equal(c3.el.offset.value, "+2559d11h11m"); assert.equal(c3.el.tol.value, 4);
  assert.deepEqual(c3.saves, ["+2559d11h11m"]);
  assert.equal(c3.el.autoInfo.innerHTML, 'The sky agrees with your time (the Moon on 4 photos). <span class="ok">Offset set to +2559d11h11m (+3 min). '
    + "Tolerance tightened to ±4 min. Solve again to use it (step 2, or Solve again on one photo in the viewer).</span>");
  assert.equal(c3.el.autoRow.hidden, true);
  assert.equal(c3.el.clkUsed.innerHTML, "<b>2026-11-09 08:14</b>");
  // only tighter: the offset is not claimed
  const c4 = clockPanel({photos: ref2, timeFit: moon});
  c4.$("offset").value = "+2559d11h11m"; c4.$("tol").value = "15";
  c4.page.drawAuto(); assert.equal(c4.el.autoRow.hidden, false);
  c4.el.autoApply.onclick();
  assert.match(c4.el.autoInfo.innerHTML, /<span class="ok">Tolerance tightened to ±4 min\. Solve again/);
  assert.doesNotMatch(c4.el.autoInfo.innerHTML, /Offset set/);
  // a new sky fit drops the old "what changed" words
  c4.page.timeFit = Object.assign({}, moon); c4.page.drawAuto();
  assert.doesNotMatch(c4.el.autoInfo.innerHTML, /tightened/);
  // more than one body, one photo: named; an hour or more as an offset
  c4.page.timeFit = Object.assign({}, moon, {pinned_by: "Jupiter and the Moon", frames: 1, files: ["x.jpg"]});
  c4.el.offset.value = "+2559d10h00m"; c4.el.tol.value = "15";
  c4.page.drawAuto();
  assert.equal(c4.el.autoInfo.innerHTML, "+1h11m ±2 min, from Jupiter and the Moon on x.jpg");
});

test("time table: Read the camera's clock now opens the old fields; Compute fills the Offset and shows it", () => {
  const c = clockPanel({photos: ref2});
  c.$("camBox").hidden = true;
  c.el.camOpen.onclick();
  assert.equal(c.el.camBox.hidden, false);
  assert.equal(c.el.camNow.value, "2026-12-16T20:00");
  const cam = between('$("camCompute").onclick', "function siteText");
  assert.match(cam, /corrMode = "offset";[\s\S]*dispatchEvent\(new Event\("change"\)\);\s+drawClock\(\);/);
});

// 0.12.8 owner "the debug should be tiered, easy to read, more detail, then fine details": drawCalibration shows
// What happened, then Steps and Fine details folds; Copy debug info copies the server's three tiers in order.
test("debug notes: three tiers in the viewer and in the copied blob", () => {
  const src = between("function drawCalibration(c, dbg)", "$(\"vCalCopy\").onclick")
    + "\nreturn {drawCalibration, debugInfo};";
  const els = {};
  const $ = (id) => (els[id] = els[id] || {hidden: true, innerHTML: "", textContent: "", open: false});
  els.appVersion = {textContent: "astro-id-0.12.8-abc1234"};
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const base = (p) => String(p).split("/").pop();
  const P = new Function("$", "esc", "base", "photos", "vIdx", src)($, esc, base, [{path: "/x/a.jpg"}], 0);
  const dbg = {about: "Debug notes.", version: "0.12.8",
    what_happened: {verdict: "solved_nothing_named", summary: "Solved: nothing named.", cause: "No photo time.",
      next_step: "Set the time.", solve_check: "Solve check: weak but checked."},
    steps: [{stage: "solve", level: "note", text: "Tried 7 field sizes"}, {stage: "time", level: "problem", text: "No photo time"}],
    fine_details: {solve: {grade: "C", stars_matched: 3}, other_notes: ["odd <note>"]}};
  P.drawCalibration({grade: "C", stars: 3, steps: [], warnings: ["no site (position): repeated"]}, dbg);
  const h = els.vCalBody.innerHTML;
  assert.ok(h.indexOf('id="vDbgWhat"') < h.indexOf('id="vDbgSteps"') && h.indexOf('id="vDbgSteps"') < h.indexOf('id="vDbgFine"'));
  assert.match(h, /<b>Solved: nothing named\.<\/b>/);
  assert.match(h, /Next step: Set the time\./);
  assert.match(h, /<span class="lv lv-problem">problem<\/span> /);
  assert.match(h, /odd &lt;note&gt;/);
  assert.ok(!h.includes("repeated"), "warnings a step already says stay out when the server built the tiers");
  assert.equal(els.vCal.hidden, false);
  // 0.15.0 (#15): an edit time is not the photo's time and says nothing about the clock
  const pf = {body: "Jupiter", delta_min: 2880, applied: true}, tm = {grade: "A", true_time: "2024-06-23T23:30:00+00:00", time_source: "exif", planet_fit: pf};
  P.drawCalibration({...tm, edit_time: true}, dbg);
  assert.ok(!/2024-06-23|clock/.test(els.vCalBody.innerHTML), els.vCalBody.innerHTML);
  P.drawCalibration(tm, dbg);
  assert.ok(/2024-06-23/.test(els.vCalBody.innerHTML) && /Jupiter: clock/.test(els.vCalBody.innerHTML));
  P.drawCalibration({grade: "C", stars: 3, steps: [], warnings: ["no site (position): repeated"]}, dbg);
  const blob = JSON.parse(P.debugInfo({}, dbg));
  assert.deepEqual(Object.keys(blob), ["about", "version", "photo", "what_happened", "steps", "fine_details"]);
  assert.equal(blob.version, "astro-id-0.12.8-abc1234");
  assert.equal(blob.photo, "a.jpg");
  // no tiers from the server (an older one): the old blob and the old list still work
  P.drawCalibration({grade: "B", steps: [{stage: "solve", text: "x"}], warnings: ["w1"]}, null);
  assert.match(els.vCalBody.innerHTML, /w1/);
  assert.ok(JSON.parse(P.debugInfo({grade: "B"}, null)).calibration);
  // 0.13.2: the fallback copy (no server blob) keeps the site rule, never the position
  const priv = JSON.parse(P.debugInfo({grade: "B", steps: [{stage: "site", text: "Site set (34.71, -118.98) from the folder: x",
    data: {site_set: true, lat: 34.71, lon: -118.98, elev_m: 140, site_rule: "folder"}}]}, null));
  const sstep = priv.calibration.steps[0];
  assert.deepEqual(sstep.data, {site_set: true, site_rule: "folder"});
  assert.equal(sstep.text, "Site set from the folder: x");
});

// ---- side panel tabs and minimize (0.12.17, plan 2026-12-18-viewer-tabs). Owner 2026-12-18: "missed minimize side
// bar when viewing, and the location, time, plate and export label, solver notes, as tabs to pick from"
function tabsPage(opts) {
  opts = opts || {};
  const store = Object.assign({}, opts.stored || {}), el = {}, handlers = {}, calls = [];
  const $ = (id) => (el[id] = el[id] || {id, hidden: false, textContent: "", innerHTML: "", checked: false, disabled: false, tabIndex: 0, attrs: {},
    focused: 0, setAttribute(k, v) { this.attrs[k] = v; }, focus() { this.focused++; },
    addEventListener(n, h) { handlers[id + ":" + n] = h; }, dispatchEvent(ev) { calls.push(["dispatch", id, ev.type]); }});
  const W = require(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "i18n.js"));
  Object.defineProperty(globalThis, "localStorage", {value: {getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = v; }},
    configurable: true, writable: true});
  globalThis.self = globalThis.self || globalThis;
  globalThis.Event = globalThis.Event || class { constructor(type) { this.type = type; } };
  const info = between("const TIME_SRC", "let vInfoData = null;");   // plateAcc, raHm, decDm, whenText, TIME_SRC, TRUST
  const src = between("/* ---- side panel tabs (0.12.17", "/* ---- side panel tabs (end) */")
    + "\nreturn {setTab, tabKey, locLines, timeLines, skyCheck, plateLines, kvHtml, drawPhotoTabs, drawVExport, vExportTick, exportOne, markAhead, infoAhead, get vTab() { return vTab; }, setExporting(v) { exportRunning = v; }};";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const tolText = (m) => m < 60 ? `±${Math.max(1, Math.round(m))} min` : `±${Math.round(m / 6) / 10} h`;
  const fineText = (d) => `${d < 0 ? "-" : "+"}${Math.abs(Math.round(d))} min`;
  let panel = opts.panel !== false;
  const env = {panel: () => panel, photos: opts.photos || [{path: "/n/06.jpg", sky: true}], vIdx: 0};
  const T = new Function("$", "CAN_STORE", "window", "VIEW_KEYS", "panelOn", "setPanel", "esc", "tolText", "fineText", "timeFit", "folders",
    "drawInfo", "openOnly", "viewerOn", "photos", "vIdx", "vPath", "api", "savedView", "exportOpts", "exPoller", "viewChangedLocal", "calls",
    "let exportRunning = false;\n" + info + "\n" + src)(
    $, true, {AstroI18n: W}, {panel: "astro-id.viewer.panel", info: "astro-id.viewer.info", tab: "astro-id.viewer.tab"},
    () => panel, (on) => { panel = on; calls.push(["setPanel", on]); }, esc, tolText, fineText, opts.timeFit || null,
    opts.folders || {}, () => calls.push(["drawInfo"]), (n) => calls.push(["openOnly", n]), () => true, env.photos, env.vIdx,
    () => env.photos[env.vIdx].path, async (p, b) => { calls.push(["api", p, b]); return {started: 1}; }, () => ({score: 52}),
    () => ({lines: true, scores: true, legend: true}), {start: () => calls.push(["poll"])}, () => calls.push(["viewChanged"]), calls);
  return {T, el: $, store, calls, panel: () => panel};
}

test("tabs (0.12.17): six tabs, one shown; arrows, Home and End move and select; remembered; a click expands a minimized panel", () => {
  const {T, el, store} = tabsPage({panel: false});
  // the reload default: Labels, not kept (nothing written on load)
  assert.equal(T.vTab, "labels"); assert.equal(el("vp-labels").hidden, false); assert.equal(el("vp-notes").hidden, true);
  assert.equal(store["astro-id.viewer.tab"], undefined);
  T.setTab("time");
  assert.equal(el("vt-time").attrs["aria-selected"], "true"); assert.equal(el("vt-time").tabIndex, 0);
  assert.equal(el("vt-labels").attrs["aria-selected"], "false"); assert.equal(el("vt-labels").tabIndex, -1);
  assert.equal(el("vp-time").hidden, false); assert.equal(el("vp-labels").hidden, true);
  assert.equal(store["astro-id.viewer.tab"], "time");
  let stop = 0;
  const key = (k) => T.tabKey({key: k, preventDefault: () => stop++});
  key("ArrowRight"); assert.equal(T.vTab, "plate"); assert.equal(el("vt-plate").focused, 1);
  key("ArrowDown"); assert.equal(T.vTab, "export", "the minimized strip is vertical: Down works too");
  key("End"); assert.equal(T.vTab, "notes"); key("ArrowRight"); assert.equal(T.vTab, "labels", "wraps");
  key("ArrowLeft"); assert.equal(T.vTab, "notes"); key("Home"); assert.equal(T.vTab, "labels");
  assert.equal(stop, 6); key("p"); assert.equal(stop, 6, "other keys go on (P still minimizes)");
  T.setTab("nonsense"); assert.equal(T.vTab, "labels");
  assert.equal(tabsPage({stored: {"astro-id.viewer.tab": "plate"}}).T.vTab, "plate", "a reload reads it back");
  // a click on a tab (a letter on the strip) expands the panel and selects it
  const h = between("$(\"vTabs\").addEventListener(\"click\", (e) => {", "});");
  assert.match(h, /if \(!panelOn\(\)\) setPanel\(true\);\s*setTab\(b\.dataset\.vtab\);/);
  // the viewer keydown leaves a handled key alone: a tab's arrows never flip the photo
  assert.match(html, /if \(e\.defaultPrevented\) return;   \/\/ 0\.12\.17/);
});

test("tabs markup: tablist, six tabs with panes, short letters for the strip, chevron on the panel", () => {
  const side = html.slice(html.indexOf('<div class="side" id="vSide">'), html.indexOf('<details class="step" id="s1">'));
  assert.match(side, /<div class="vtabs" id="vTabs" role="tablist" aria-label="Side panel" data-i18n-aria-label="vtab\.list">/);
  const tabs = [...side.matchAll(/role="tab" id="vt-(\w+)" data-vtab="\1" aria-controls="vp-\1"/g)].map((m) => m[1]);
  assert.deepEqual(tabs, ["labels", "location", "time", "plate", "export", "notes"]);
  for (const id of tabs) {
    assert.match(side, new RegExp(`<div role="tabpanel" id="vp-${id}" data-vpane="${id}" aria-labelledby="vt-${id}" tabindex="0"`));
    assert.ok(en[`vtab.${id}`] && en[`vtab.${id}_s`], id);
  }
  assert.deepEqual(tabs.map((id) => en[`vtab.${id}`]), ["Labels", "Location", "Time", "Plate", "Export", "Notes"]);
  assert.match(side, /<button type="button" id="vMin" class="vmin" aria-controls="vSide" aria-expanded="true" title="Minimize panel \(P\)"/);
  assert.equal(en["viewer.min_tip"], "Minimize panel (P)");
  // phone: stacked, the bar scrolls, minimized = the bar
  assert.match(html, /@media \(max-width: 760px\) \{ \.viewer, \.viewer\.vmini \{ grid-template-columns:minmax\(0, 1fr\); \}/);
  assert.match(html, /\.vtabs, \.viewer\.vmini \.vtabs \{ flex-wrap:nowrap; overflow-x:auto; flex-direction:row; \}/);
});

// photo 06-like calibration (the folder's -9h41m offset, no site, weak but checked): what the tabs say
const CAL06 = {assumed_time: "2017-01-30T12:23:18-08:00", true_time: "2017-01-30T12:23:18-08:00", time_source: "config", time_tolerance_min: 120,
  center_ra_deg: 63.482, center_dec_deg: 21.864, fov_deg: [19.7, 14.2], grade: "C", rms_px: 0.98, stars: 17, solve_trust: "weak_but_checked",
  steps: [{stage: "detect", data: {image: [4288, 3216]}}, {stage: "time", data: {exif_raw: "2017-01-30T22:04:18", offset_applied: "-9h41m", time_source: "config",
    true_time: "2017-01-30T12:23:18-08:00"}}, {stage: "site", data: {site_set: false}}]};

test("Location, Time, Plate tabs: this photo's facts from its calibration (06-like)", () => {
  const {T, el} = tabsPage({timeFit: {frames: 1, offset: "-9h41m"}});
  assert.deepEqual(T.locLines({}, CAL06, []), [["Site", "no site set"], ["Source", "none"]]);
  const site = {stage: "site", data: {site_set: true, lat: 34.71, lon: -118.98, elev_m: 140.4}};
  assert.deepEqual(T.locLines({gps: [34.712, -118.981]}, {steps: [site]}, [{name: "Home field", lat: 34.71, lon: -118.98}]),
    [["Site", "Home field (34.71, -118.98)"], ["Elevation", "140 m"], ["Source", "photo GPS"]]);
  assert.deepEqual(T.locLines({gps: [null, null]}, {steps: [site]}, []), [["Site", "34.71, -118.98"], ["Elevation", "140 m"], ["Source", "folder setting"]]);
  assert.deepEqual(T.locLines({}, null, []), [], "not solved: no rows");
  assert.deepEqual(T.timeLines({}, CAL06, null, "The sky agrees with your time (Jupiter on 01.jpg)."), [
    ["Camera says", "2017-01-30 22:04"],
    ["Your offset", "-9h41m → time used 2017-01-30 12:23 UTC-08:00 · photo + folder offset"],
    ["Rule", "camera time + folder offset"],
    ["Sky check", "nothing in this photo pins the time. Folder: The sky agrees with your time (Jupiter on 01.jpg)."]]);
  // a planet fit on the photo: agrees within its uncertainty, or suggests a change
  const pf = (delta) => Object.assign({}, CAL06, {planet_fit: {body: "Jupiter", delta_min: delta, uncertainty_min: 116.8, clear: true}});
  assert.equal(T.timeLines({}, pf(0.3), null, "")[3][1], "agrees (Jupiter ±1.9 h)");
  assert.equal(T.timeLines({}, Object.assign(pf(0), {planet_fit: {body: "Jupiter", delta_min: 12, uncertainty_min: 5, clear: true}}), null, "")[3][1], "Jupiter suggests +12 min ±5 min");
  // no photo time: dated from the planets (02-like), or the PC clock (07-like)
  const c02 = {true_time: "2024-08-14T03:51:00+00:00", time_source: "sky", steps: [{stage: "time", data: {accepted: true, bodies: ["Mars", "Jupiter"], uncertainty_min: 11}}]};
  assert.deepEqual(T.timeLines({}, c02, null, ""), [["Camera says", "no time in the photo"],
    ["Your offset", "not used → time used 2024-08-14 03:51 UTC · dated from the planets"], ["Rule", "dated from the planets"], ["Sky check", "dated from Mars and Jupiter ±11 min"]]);
  // #23: a set time the planets overruled is said, with both times, never only "dated from the planets"
  const c23 = {true_time: "2024-08-14T03:51:00+00:00", time_source: "sky", steps: [{stage: "time", data: {accepted: true, bodies: ["Mars", "Jupiter"],
    uncertainty_min: 11, trigger: "set_time_contradicted", set_time: "2026-12-15T22:10-08:00"}}]};
  const r23 = T.timeLines({}, c23, null, "");
  assert.deepEqual(r23.find((r) => r[0] === "Your set time"),
    ["Your set time", "2026-12-15 22:10 UTC-08:00 was not used: the planets in this photo give 2024-08-14 03:51 UTC"]);
  assert.ok(!T.timeLines({}, c02, null, "").some((r) => r[0] === "Your set time"), "no set time: no such row");
  const c23edit = JSON.parse(JSON.stringify(c23)); c23edit.steps[0].data.set_time = null;
  assert.ok(!T.timeLines({}, c23edit, null, "").some((r) => r[0] === "Your set time"), "a file's edit time is no set time");
  const c07 = {assumed_time: "2026-12-18T09:54:26-08:00", time_source: "clock", steps: [{stage: "time", data: {time_source: "clock", assumed_time: "2026-12-18T09:54:26-08:00"}}]};
  assert.deepEqual(T.timeLines({}, c07, null, "")[1], ["Your offset", "not used → time used 2026-12-18 09:54 UTC-08:00 · assumed: this computer's clock"]);
  assert.deepEqual(T.timeLines({date_taken: "2026-01-02T03:04:05"}, null, null, ""), [["Camera says", "2026-01-02 03:04"]], "not solved: the camera only");
  // 0.13.1: a time corrected in Facet shows the camera's own time, the correction and its offset, and the rule
  const fx = {date_taken: "2026:11:07 20:37:00", date_manually_set: true, date_taken_camera: "2026:11:07 20:34:00", time_correction: "+3m"};
  assert.deepEqual(T.timeLines(fx, null, null, ""), [["Camera says", "2026-11-07 20:34"], ["Corrected in Facet", "2026-11-07 20:37 (+3m)"],
    ["Rule", "Facet's corrected time"]], "not solved: camera, correction, rule");
  const solved = T.timeLines(fx, {true_time: "2026-11-07T20:37:00-08:00", time_source: "facet", steps: [{stage: "time", data: {time_source: "facet", time_rule: "hint", exif_raw: "2026-11-07T20:34:00"}}]}, null, "");
  assert.deepEqual(solved.slice(0, 2), [["Camera says", "2026-11-07 20:34"], ["Corrected in Facet", "2026-11-07 20:37 (+3m)"]]);
  assert.equal(solved.find((r) => r[0] === "Rule")[1], "Facet's corrected time");
  // an older Facet (no camera time, no offset) shows exactly what it did before
  assert.deepEqual(T.timeLines({date_taken: "2026:11:07 20:37:00", date_manually_set: true}, null, null, ""), [["Camera says", "2026:11:07 20:37:00"]]);
  assert.deepEqual(T.plateLines(CAL06, null), [["Plate accuracy", "weak but checked"], ["Stars matched", "17"], ["Fit error", "0.98 px"],
    ["Centre", "RA 4h 14m · Dec +21° 52′"], ["Field", "19.7° × 14.2°"], ["Scale", "17″ per pixel"]]);
  assert.deepEqual(T.plateLines({}, null), []);
  T.drawPhotoTabs({}, CAL06, null);
  assert.match(el("vPlateT").innerHTML, /<tr><th scope="row">Fit error<\/th><td>0\.98 px<\/td><\/tr>/);
  assert.match(el("vLoc").innerHTML, /no site set/);
  T.drawPhotoTabs({}, null, null);
  assert.equal(el("vPlateT").innerHTML, '<tr><td class="muted">Not plate solved yet.</td></tr>');
});

test("Export tab: its ticks drive step 6's (one state); Export this photo = api/export with this one path", async () => {
  const {T, el, calls} = tabsPage();
  el("exLines").checked = true; el("exScores").checked = false; el("exLegend").checked = true;
  T.drawVExport();
  assert.equal(el("vExLines").checked, true); assert.equal(el("vExScores").checked, false); assert.equal(el("vExBtn").disabled, false);
  T.vExportTick({target: {id: "vExScores", checked: true}});
  assert.equal(el("exScores").checked, true, "step 6's tick is the state"); assert.equal(el("vScores").checked, true);
  assert.deepEqual(calls.filter((c) => c[0] === "dispatch"), [["dispatch", "exScores", "change"]], "step 6's own change path (autosave)");
  assert.ok(calls.some((c) => c[0] === "viewChanged"), "scores redraw the viewer");
  T.vExportTick({target: {id: "vExLegend", checked: false}});
  assert.equal(el("exLegend").checked, false);
  await Promise.all([T.exportOne(), T.exportOne()]);   // a double click: one export
  assert.equal(calls.filter((c) => c[0] === "api").length, 1);
  const [, p, body] = calls.find((c) => c[0] === "api");
  assert.equal(p, "api/export"); assert.deepEqual(body.paths, ["/n/06.jpg"]);
  assert.deepEqual(body.options, {lines: true, scores: true, legend: true}); assert.deepEqual(body.view, {score: 52});
  assert.ok(calls.some((c) => c[0] === "poll")); assert.equal(el("vExBtn").disabled, true);
  assert.match(el("vExSt").innerHTML, /exporting/);
  // a photo with no sky labels: nothing to export
  const n = tabsPage({photos: [{path: "/n/x.jpg"}]});
  n.T.drawVExport(); assert.equal(n.el("vExBtn").disabled, true); assert.equal(n.el("vExSt").textContent, "No sky labels for this photo yet: nothing to export.");
  // pollExport writes the result line into the tab and keeps it while that photo is shown
  assert.match(html, /if \(vExporting\) \{   \/\/ started from the viewer's Export tab/);
  assert.match(html, /if \(vExporting \|\| vExSaid === path\) return;/);
});

test("Location and Time tabs (0.12.19): the photo's own GPS, used or not; the offset applied or not, and why", () => {
  // owner 2026-12-18: "site info on side is wrong, all photos show none" / "I don't trust the time offset"
  const {T} = tabsPage();
  const own = {photo_gps: [47.621641, 6.896791, 365], gps: [47.621641, 6.896791], gps_source: "photo"};
  // solved before 0.12.19 (no site): the photo's GPS is shown, not used by that solve
  assert.deepEqual(T.locLines(own, CAL06, []), [["Site", "no site set"], ["Source", "none"],
    ["Photo GPS", "47.6216, 6.8968 · not used by this solve: solve again"]]);
  const site = {stage: "site", data: {site_set: true, lat: 47.62, lon: 6.9, elev_m: 365}};
  assert.deepEqual(T.locLines(own, {steps: [site]}, []), [["Site", "47.62, 6.90"], ["Elevation", "365 m"], ["Source", "photo GPS"]]);
  assert.deepEqual(T.locLines(own, null, []), [["Photo GPS", "47.6216, 6.8968"]], "not solved yet: its GPS still shows");
  // a folder site the solve used although the photo has GPS elsewhere: folder setting, the photo's GPS named unused
  const folderSite = {stage: "site", data: {site_set: true, lat: 34.71, lon: -118.98}};
  assert.deepEqual(T.locLines(own, {steps: [folderSite]}, []).slice(-2), [["Source", "folder setting"], ["Photo GPS", "47.6216, 6.8968 · not used by this solve: solve again"]]);
  const time = (data) => ({true_time: "2012-04-11T21:53:52+02:00", time_source: data.time_source, steps: [{stage: "time", data}]});
  const other = T.timeLines({}, time({exif_raw: "2012-04-11T21:53:52", offset_applied: "+00m", time_source: "exif", camera: "NIKON D300",
    clock_camera: "NIKON D5500", clock_note: "other_camera", zone: "+02:00", zone_source: "from the site"}), null, "");
  assert.deepEqual(other.slice(0, 4), [["Camera says", "2012-04-11 21:53"], ["Camera", "NIKON D300"],
    ["Your offset", "not applied (the folder's offset is for NIKON D5500, another camera) → time used 2012-04-11 21:53 UTC+02:00 · from the photo"],
    ["Time zone", "+02:00 from the site"]]);
  const match = T.timeLines({}, time({exif_raw: "2019-06-23T23:30:01", offset_applied: "-9h41m", time_source: "config", camera: "NIKON D5500",
    clock_camera: "NIKON D5500", clock_note: "camera_match"}), null, "");
  assert.match(match[2][1], /^-9h41m \(for NIKON D5500\) → /);
  const unknown = T.timeLines({camera: "?"}, time({exif_raw: "2019-06-23T23:30:01", offset_applied: "+00m", time_source: "exif",
    clock_camera: "NIKON D5500", clock_note: "camera_unknown"}), null, "");
  assert.match(unknown.find((r) => r[0] === "Your offset")[1], /^not applied \(the folder's offset is for NIKON D5500; this photo names no camera\)/);
});

test("Time and Location (0.13.2): yours / Facet's conflict line, the clock-change row", () => {
  const {T} = tabsPage();
  const time = {true_time: "2024-06-23T23:40:01+02:00", time_source: "facet", steps: [{stage: "time", data: {time_source: "facet", time_rule: "folder_photo",
    exif_raw: "2024-06-23T23:30:01", zone: "+02:00", zone_source: "set for this photo"}}]};
  const p = {date_taken: "2024:06:23 23:35:00", date_manually_set: true, date_taken_camera: "2024:06:23 23:30:01", time_correction: "+4m59s",
    info: {time: {rule: "folder_photo", time: "2024-06-23T23:40:01+02:00"}}};
  const rows = T.timeLines(p, time, null, "");
  assert.deepEqual(rows[rows.length - 1], ["Yours / Facet's", "2024-06-23 23:40 UTC+02:00 / 2024-06-23 23:35, using yours"]);
  // the same time in both, or no Facet correction: no line
  assert.ok(!T.timeLines({...p, date_taken: "2024:06:23 23:40:01"}, time, null, "").some((r) => r[0] === "Yours / Facet's"));
  assert.ok(!T.timeLines({...p, date_manually_set: false}, time, null, "").some((r) => r[0] === "Yours / Facet's"));
  // a site of yours beside a different one set in Facet
  const site = {stage: "site", data: {site_set: true, lat: 45.5, lon: 6.5, site_rule: "folder_photo"}};
  const loc = T.locLines({gps: [32.7, -117.0], gps_source: "facet-manual", info: {site: {rule: "folder_photo", lat: 45.5, lon: 6.5}}}, {steps: [site]}, []);
  assert.deepEqual(loc[loc.length - 1], ["Yours / Facet's", "45.5000, 6.5000 / 32.7000, -117.0000, using yours"]);
  assert.ok(!T.locLines({gps: [32.7, -117.0], gps_source: "facet-exif", info: {site: {lat: 45.5, lon: 6.5}}}, {steps: [site]}, []).some((r) => r[0] === "Yours / Facet's"));
  // labels sent to Facet without the position (share_site off): the rule, not "no site"
  assert.deepEqual(T.locLines({}, {steps: [{stage: "site", data: {site_set: true, site_rule: "folder"}}]}, []),
    [["Site", "set (the position stays on the computer that solved it)"], ["Source", "the folder's site"]]);
  // a wall time in the hour the clocks skipped
  const gap = T.timeLines({}, {true_time: "2026-03-08T03:30:00-07:00", time_source: "config", steps: [{stage: "time", data: {time_source: "config",
    exif_raw: "2026-03-08T02:30:00", offset_applied: "+00m", zone: "-07:00", zone_source: "set for the folder", zone_note: "gap"}}]}, null, "");
  assert.deepEqual(gap.find((r) => r[0] === "Clock change"), ["Clock change", "this time does not exist in this zone (the clocks went forward): read one hour later"]);
});

test("step 2 (0.12.19): For camera in a mixed folder, the mixed-folder warning, and Auto never across cameras or zones", () => {
  // owner 2026-12-18: "different dates and times, and same offset"; Fable: default to the camera with the most timed photos
  const mixed = [{path: "D:/n/a.jpg", camera: "NIKON D5500", date_taken: "2019:06:23 23:30:01"},
    {path: "D:/n/b.jpg", camera: "NIKON D300", date_taken: "2012:04:11 21:53:52"},
    {path: "D:/n/c.jpg", camera: "NIKON D300", date_taken: "2012:04:11 22:10:00"}];
  const el = {};
  const $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", innerHTML: "", value: "", addEventListener() {}});
  const esc = (s) => String(s ?? "");
  const src = between("let clockCamSaved", "function drawTime(f)");
  // 0.13.0: the mixed-folder warning shows only when a photo shows a Sun, Moon or planet (bodiesShown)
  let bodies = 1;
  const mk = (photos) => new Function("$", "B", "esc", "sameCam", "photos", "drawTime", "drawAuto", "autosave", "bodiesShown",
    src.replace("let clockCamSaved", "var clockCamSaved") + "\nreturn {mixText, drawClockCam, set saved(v) { clockCamSaved = v; }};")(
    $, B, esc, (a, b) => !!a && a.toLowerCase() === String(b || "").toLowerCase(), photos, () => {}, () => {}, () => {}, () => bodies);
  const p = mk(mixed);
  // the select's value: a stub keeps what was set (no option check)
  p.drawClockCam(true);
  assert.equal(el.clockCamRow.hidden, false); assert.equal(el.clockCam.value, "NIKON D300", "most timed photos");
  assert.match(el.clockCam.innerHTML, /<option value="NIKON D300">NIKON D300 \(2 photos\)<\/option><option value="NIKON D5500">NIKON D5500 \(1 photo\)<\/option><option value="">All cameras<\/option>/);
  assert.equal(el.mixWarn.hidden, false);
  assert.equal(el.mixWarn.textContent, "This folder holds photos from 2 cameras on 2 nights: one clock offset can't fit them all. Put each outing in its own folder (see the guide). The offset applies only to the camera under For camera.");
  bodies = 0; p.drawClockCam(true);
  assert.equal(el.mixWarn.hidden, true, "0.13.0: no Sun, Moon or planet in any photo: the mix does not matter, no warning");
  bodies = 1; p.drawClockCam(true);
  // a folder with no astro-id.json: drawTime() with no setup; a select never filled is no choice yet (review)
  const fresh = mk(mixed); el.clockCam.options = []; el.clockCam.value = "";
  fresh.drawClockCam(false);
  assert.equal(el.clockCam.value, "NIKON D300", "never filled: the default, not All cameras");
  el.clockCam.options = [{value: "NIKON D300"}]; el.clockCam.value = "";
  fresh.drawClockCam(false);
  assert.equal(el.clockCam.value, "", "a choice made (All cameras) is kept");
  delete el.clockCam.options;
  const tie = mk([mixed[0], mixed[1]]);
  tie.drawClockCam(true);
  assert.equal(el.clockCam.value, "", "a tie: All cameras, never the first name");
  p.saved = "NIKON D5500"; p.drawClockCam(true);
  assert.equal(el.clockCam.value, "NIKON D5500", "the saved camera");
  const single = mk([mixed[1], mixed[2]]);
  single.drawClockCam(true);
  assert.equal(el.clockCamRow.hidden, true, "one camera on one night: no choice, no warning"); assert.equal(el.mixWarn.hidden, true);
  assert.equal(mk([mixed[0], {camera: "NIKON D5500", date_taken: "2019:06:25 22:00:00"}]).mixText(),
    "This folder holds photos from 2 nights: a clock offset found on one night may not fit the others. Put each outing in its own folder (see the guide).");
  // Auto: a fit made in this PC's guessed zone is shown, never offered; the camera is named in a mixed folder
  const c = clockPanel({photos: mixed, timeFit: {frames: 1, files: ["a.jpg"], pinned_by: "Jupiter", offset: "-9h41m", delta_min: -581,
    spread_min: 116.8, tolerance_min: 119, camera: "NIKON D5500", zone_guess: true}});
  c.$("offset").value = ""; c.$("tol").value = "120";
  c.page.drawAuto();
  assert.equal(c.el.autoRow.hidden, true, "no Use");
  assert.match(c.el.autoInfo.innerHTML, /^Jupiter on a\.jpg puts the clock -9h41m off, but that photo&#39;s time zone is this computer&#39;s/);
  assert.match(c.el.autoInfo.innerHTML, /Camera: NIKON D5500\.$/);
  c.$("autoApply").onclick();                                   // a stale click: nothing written (review)
  assert.equal(c.$("offset").value, ""); assert.equal(c.saves.length, 0);
  // a fit in a known zone: Use sets the offset and the camera it came from
  const u = clockPanel({photos: mixed, timeFit: {frames: 1, files: ["a.jpg"], pinned_by: "Jupiter", offset: "+12m", delta_min: 12,
    spread_min: 3, tolerance_min: 5, camera: "NIKON D5500"}});
  u.$("offset").value = ""; u.$("tol").value = "15";
  u.$("clockCam").options = [{value: "NIKON D300"}, {value: "NIKON D5500"}, {value: ""}]; u.$("clockCam").value = "NIKON D300";
  u.page.drawAuto();
  assert.equal(u.el.autoRow.hidden, false);
  u.$("autoApply").onclick();
  assert.equal(u.$("offset").value, "+12m"); assert.equal(u.$("clockCam").value, "NIKON D5500");
  assert.match(u.el.autoInfo.innerHTML, /For camera NIKON D5500\./);
  // the step 2 table's reference photo is one of the camera the offset is for
  const r = clockPanel({photos: mixed});
  r.$("clockCam").value = "NIKON D5500"; r.page.drawClock();
  assert.equal(r.el.clkCamera.textContent, "2019-06-23 23:30");
  r.$("clockCam").value = "NIKON D300"; r.page.drawClock();
  assert.equal(r.el.clkCamera.textContent, "2012-04-11 21:53");
  r.$("clockCamRow").hidden = true; r.$("clockCam").value = "NIKON D5500"; r.page.drawClock();
  assert.equal(r.el.clkCamera.textContent, "2012-04-11 21:53", "no choice shown: the first photo by camera time");
});

test("a photo with only the time its file was last changed never gives the camera's time (0.15.0, #15)", () => {
  const {T} = tabsPage({timeFit: null});
  const cal = {true_time: "2024-06-23T23:30:00+00:00", time_source: "exif", steps: [{stage: "time", data: {time_source: "exif",
    time_rule: "exif", exif_raw: "2024-06-23T23:30:00", offset_applied: "+00m", clock_note: "edit_time"}}]};
  const rows = T.timeLines({date_taken: "2024:06:23 23:30:00", edit_time: true}, cal, null, "");
  assert.deepEqual(rows[0], ["Camera says", "no time in the photo"]);
  assert.ok(rows.some((r) => r[1] === "when the file was last changed (the photo has no capture time)"));
  assert.ok(!rows.some((r) => /camera time/.test(r[1])), JSON.stringify(rows));
  assert.deepEqual(T.timeLines({date_taken: "2024:06:23 23:30:00", edit_time: true}, null, null, "")[0], ["Camera says", "no time in the photo"]);
  assert.ok(!/hhmm\(p\.date_taken\)/.test(html.replace(/const shotHm.*/, "")), "the list and the viewer header leave an edit time out");
  const fit = {true_time: "2024-06-23T23:30:00+00:00", time_source: "exif", steps: [], planet_fit: {body: "Jupiter", delta_min: 2880, uncertainty_min: 20, clear: true}};
  const sky = (c) => T.timeLines({date_taken: "2024:06:23 23:30:00"}, c, null, "").find((r) => r[0] === "Sky check")[1];
  assert.ok(/Jupiter/.test(sky(fit)) && !/Jupiter/.test(sky({...fit, edit_time: true})), "the sky check does not measure an edit time");
  const failed = T.timeLines({date_taken: "2024:06:23 23:30:00", edit_time: true}, {true_time: "2024-06-23T23:30:00+00:00", time_source: "exif", steps: [{stage: "solve", data: {}}]}, null, "");
  assert.equal(failed[0][1], "no time in the photo");
  assert.ok(failed.some((r) => r[1] === "when the file was last changed (the photo has no capture time)") && !failed.some((r) => /from the photo/.test(r[1])), JSON.stringify(failed));
  assert.match(T.timeLines({date_taken: "2024:06:23 23:30:00"}, {true_time: "2024-06-23T23:30:00+00:00", time_source: "exif", steps: [{stage: "solve", data: {}}]}, null, "")[0][1], /23:30/);
  assert.match(html, /time: \(p\) => p\.edit_time \? null : p\.date_taken/, "sorting by time puts it last");
  assert.match(html, /p\.date_manually_set \|\| p\.edit_time \|\|/, "the reference photo skips it");
  const mix = B.folderMix([{date_taken: "2024:06:23 23:30:00", edit_time: true, camera: "X"}, {date_taken: "2024:06:20 23:30:00", camera: "X"}]);
  assert.deepEqual([mix.nights, mix.cameras[0].n], [1, 2]);
});

// ---- panel polish 0.15.2 (plan 2026-12-22-panel-polish, B-P25 to B-P31) ---
test("B-P28: the folder's mixed-cameras line is left out of the Time tab of a photo with its own time", () => {
  const {T} = tabsPage();
  globalThis.mixText = () => "This folder holds photos from 6 cameras on 6 nights";
  globalThis.bodiesShown = () => 5;
  try {
    const cal = (data) => ({true_time: "2012-04-11T21:53:52+02:00", time_source: "config", steps: [{stage: "time", data: Object.assign({time_source: "config", exif_raw: "2012-04-11T21:53:52"}, data)}]});
    const folderRow = (rows) => rows.some((r) => r[0] === "Folder");
    assert.ok(folderRow(T.timeLines({}, cal({time_rule: "exif_offset", offset_applied: "+00m"}), null, "")), "the folder offset: the line stays");
    for (const rule of ["photo_file", "folder_photo", "xmp", "hint"])
      assert.ok(!folderRow(T.timeLines({}, cal({time_rule: rule}), null, "")), rule);
    assert.ok(!folderRow(T.timeLines({}, cal({time_rule: "exif_offset", photo_offset: "+1h"}), null, "")), "its own offset");
    assert.ok(!folderRow(T.timeLines({info: {time: {rule: "photo_file", time: "2012-04-11T22:00:00"}}}, cal({time_rule: "exif_offset"}), null, "")),
      "set for this photo, not solved again yet");
    assert.ok(!folderRow(T.timeLines({info: {time: {rule: "folder_photo", time: "2012-04-11T22:00:00"}}, date_taken: "2012:04:11 21:53:52"}, null, null, "")),
      "not solved yet, a time of its own");
    assert.ok(folderRow(T.timeLines({date_taken: "2012:04:11 21:53:52"}, null, null, "")), "not solved yet, no time of its own");
  } finally { delete globalThis.mixText; delete globalThis.bodiesShown; }
});

test("B-P31: after Set or Clear the Time / Location tab says its rows change after Solve again, until a saved solve", () => {
  const {T, el} = tabsPage();
  const p = {path: "/n/06.jpg"}, cal = {true_time: "2012-04-11T21:53:52+02:00", time_source: "exif",
    steps: [{stage: "time", data: {time_source: "exif", exif_raw: "2012-04-11T21:53:52"}}, {stage: "site", data: {site_set: false}}]};
  T.drawPhotoTabs(p, cal, null);
  assert.doesNotMatch(el("vTime").innerHTML, /Until Solve again/);
  T.markAhead(p.path, {time: "2012-04-11T22:00:00"});
  T.drawPhotoTabs(p, cal, null);
  assert.match(el("vTime").innerHTML, /<th scope="row">Until Solve again<\/th><td>the rows above are from the last solve; they change after Solve again<\/td>/);
  assert.doesNotMatch(el("vLoc").innerHTML, /Until Solve again/, "a time change says nothing in Location");
  T.markAhead(p.path, {clear: ["site"]});
  T.drawPhotoTabs(p, cal, null);
  assert.match(el("vLoc").innerHTML, /Until Solve again/);
  T.drawPhotoTabs(p, null, null);
  assert.doesNotMatch(el("vTime").innerHTML, /Until Solve again/, "not solved yet: there are no solve rows to be stale");
  T.markAhead("/n/07.jpg", {notes: "x"});
  assert.ok(!T.infoAhead.has("/n/07.jpg"), "notes change no tab");
  assert.match(between("function rowDone(ev)", "\n}"), /if \(ev\.saved\) \{ undoMark\.set\(r\.path, true\); infoAhead\.delete\(r\.path\); \}/);
  assert.match(between("async function savePhotoInfo(body)", "\n}"), /const r = await api\("api\/photo-info", Object\.assign\(\{path\}, body\)\);\n\s+if \(typeof markAhead === "function"\) markAhead\(path, body\);/);
});

test("B-P31: a site save keeps every open step open and says why Plate solve waits; step 1 never points at itself", async () => {
  const src = between("// B-P31: the steps open now", "function openOnly(n)");
  const el = {}, steps = ["s1", "s3", "s4"].map((id) => ({id, open: id !== "s4"}));
  const $ = (id) => (el[id] = el[id] || {disabled: false, title: "", textContent: ""});
  const k = new Function("$", "document", "t", src + "\nreturn {openSteps, holdSolve};")(
    $, {querySelectorAll: () => steps}, (key) => ({"solve.wait_save": "Saving folder info..."}[key] || key));
  const was = k.openSteps();
  assert.deepEqual(was, ["s1", "s3"]);
  steps.forEach((d) => { d.open = d.id === "s4"; });   // the reload after the save opened another step
  k.openSteps(was);
  assert.deepEqual(steps.map((d) => d.open), [true, true, false]);
  k.holdSolve(true);
  assert.deepEqual([el.solve.disabled, el.solve.title, el.solveWait.textContent], [true, "Saving folder info...", "Saving folder info..."]);
  k.holdSolve(false, false);
  assert.deepEqual([el.solve.disabled, el.solve.title, el.solveWait.textContent], [false, "", ""]);
  k.holdSolve(true); k.holdSolve(false, true);
  assert.equal(el.solve.disabled, true, "a Solve that was disabled before stays so");
  const apply = between('$("locApply").onclick = async () => {', "\n};");
  assert.match(apply, /openWas = openSteps\(\);\n\s+holdSolve\(true\);/);
  assert.match(apply, /if \(keepOpen\) openSteps\(openWas\);/);
  assert.doesNotMatch(apply, /openOnly\(1\)/);
  assert.match(apply, /finally \{ holdSolve\(false, solveWas\); \}/);
  assert.match(html, /<span id="solveWait" class="muted small" role="status"><\/span><span id="solveinfo"/);
  const en = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "i18n", "en.json"), "utf8"));
  assert.doesNotMatch(en["auto.zone_guess"], /step 1/);
  assert.match(en["auto.zone_guess"], /Set the site above or the camera clock zone/);
  assert.match(html, /timeFit && timeFit\.frames && timeFit\.offset && !timeFit\.zone_guess \? \$\("autoInfo"\)/, "the viewer never shows 'the site above'");
});

test("B-P30: a load start cancels the old set's thumbnail requests; a late answer is not drawn, an unshown image not asked for", async () => {
  const src = between("const thumbs = new Map();", "\n/* ------------------------------------------------------------------ init");
  const asked = [], pend = [];
  const API = {blob: (p, sig) => { asked.push(p); return new Promise((ok, no) => {
    pend.push({ok, no}); if (sig) sig.addEventListener("abort", () => no(Object.assign(new Error("aborted"), {aborted: true}))); }); }};
  globalThis.URL.createObjectURL = globalThis.URL.createObjectURL || (() => "blob:x");
  const k = new Function("API", src + "\nreturn {queueThumb, stopThumbs, resumeThumbs, get q() { return thumbQ.length; }, get busy() { return thumbBusy; }};")(API);
  const imgs = Array.from({length: 6}, () => ({src: "", alt: "", isConnected: true}));
  imgs.forEach((im, i) => k.queueThumb(im, "/old/" + i + ".jpg"));
  assert.equal(asked.length, 4, "four at a time");
  assert.equal(k.q, 2);
  k.stopThumbs();
  assert.equal(k.q, 0, "the queue of the old set is emptied");
  assert.equal(k.busy, 0);
  await new Promise((r) => setTimeout(r, 0));
  assert.ok(imgs.every((im) => im.src === "" && im.alt === ""), "a cancelled request draws nothing");
  const gone = {src: "", isConnected: false}, shown = {src: "", isConnected: true};
  k.queueThumb(gone, "/new/0.jpg"); k.queueThumb(shown, "/new/1.jpg");
  assert.deepEqual(asked.slice(4), ["api/thumb?size=96&path=%2Fnew%2F1.jpg"], "the image no longer in the page is skipped");
  assert.ok(html.includes('if (typeof stopThumbs === "function") stopThumbs();   // B-P30'), "loadBegin stops them");
  // a load that ends without new rows (the File Explorer window cancelled, a refusal): the rows shown ask again
  const left = {src: "", isConnected: true, dataset: {thumb: "/old/5.jpg"}, getAttribute: () => ""};
  const done = {src: "blob:y", isConnected: true, dataset: {thumb: "/old/1.jpg"}, getAttribute: () => "blob:y"};
  globalThis.document = {querySelectorAll: () => [left, done]};
  try { k.resumeThumbs(); } finally { delete globalThis.document; }
  assert.equal(asked.at(-1), "api/thumb?size=96&path=%2Fold%2F5.jpg");
  assert.equal(asked.filter((a) => a.includes("%2Fold%2F1.jpg")).length, 1, "a shown thumbnail is not asked again");
  assert.match(html, /else if \(typeof resumeThumbs === "function"\) resumeThumbs\(\);   \/\/ B-P30: cancelled/);
  assert.equal((html.match(/if \(typeof resumeThumbs === "function"\) resumeThumbs\(\); \}/g) || []).length, 3, "File Explorer error, loadScope, manualLoad");
});

test("#28: the viewer names a photo's spot from its own folder's site first, not another folder's at the same spot", () => {
  const src = between("function sitesFor(p) {", "let vInfoData");
  const folders = {"D:/a": {site: {name: "Field A", lat: 10, lon: 20}}, "D:/b": {site: {name: "Field B", lat: 10, lon: 20}}, "D:/c": {}};
  const sitesFor = new Function("folders", src + "\nreturn sitesFor;")(folders);
  assert.deepEqual(sitesFor({path: "D:\\b\\x.jpg"}).map((s) => s.name), ["Field B", "Field A"], "before: Field A first");
  assert.deepEqual(sitesFor({path: "D:/a/x.jpg"}).map((s) => s.name), ["Field A", "Field B"]);
  assert.deepEqual(sitesFor(null).map((s) => s.name), ["Field A", "Field B"]);
  assert.match(html, /infoLines\(vInfoData\[0\], vInfoData\[1\], vInfoData\[2\], sitesFor\(vInfoData\[0\]\)\)/);
  assert.match(html, /\$\("vLoc"\)\.innerHTML = kvHtml\(locLines\(p, c, sitesFor\(p\)\)/);
});
