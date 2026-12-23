// Standalone (local folders) controls of the panel page: the block between the "standalone" and setupSummary markers,
// run against stub elements and a scripted api. Facet mode is checked through the page's own inFacet and markup.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {en} = require("./i18n-env.js");   // t, th, tx, raw: the page's word helpers, English
const EN = JSON.stringify(en);   // the English words (moved out of the page into i18n/en.json)

const html = fs.readFileSync(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "index.html"), "utf8");
const B = require(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "bridge.js"));

function between(a, b) {
  const i = html.indexOf(a), j = html.indexOf(b, i);
  assert.ok(i >= 0 && j > i, `markers not found: ${a} .. ${b}`);
  return html.slice(i, j);
}
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const plural = (n, one, many) => `${n} ${n === 1 ? one : (many || one + "s")}`;
const tick = () => new Promise((r) => setTimeout(r, 0));
const noSeq = (b) => { const {seq, ...rest} = b; assert.ok(Number.isInteger(seq) && seq > 1e12, "the load number is seeded from the clock"); return rest; };

// A click on a delegated control: the handler asks e.target.closest("[data-x]").
const click = (el, attr, data) => el.onclick({target: {closest: (sel) => sel === `[${attr}]` ? {dataset: data} : null}});

function localPanel(server, init) {
  init = init || {};
  const el = {};
  const $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", innerHTML: "", value: "", disabled: false, title: "",
    parentElement: {hidden: false}, addEventListener() {}, focus() {}, setAttribute() {},
    querySelector: function () { return this._q = this._q || {firstChild: {nodeValue: "6. Export labeled copies "}}; }});
  const calls = [], loads = [];
  const api = async (p, body) => {
    calls.push([p, body]);
    const r = typeof server === "function" ? server(p, body) : server[p];
    if (r instanceof Error) throw r;
    return r;
  };
  const src = between("/* ------------------------------------- standalone", "\nfunction setupSummary");
  const siteText = (s) => `${s.lat}, ${s.lon}` + (s.elev_m != null ? `, ${s.elev_m}` : "");
  const mk = new Function("B", "$", "api", "esc", "plural", "S", "loaded", "drawStatus", "saveWord", "document", "base", "siteText", "clearOldRows", "redrawLoaded", "location",
    "let state = S.state, albums = [], photos = S.photos || [], loadedKey = S.loadedKey || '', loadedLabel = '', loadedAlbum = null, lastManual = null,"
    + " scopeReq = 'x', lastAlbumId = null, loadingNow = false, LOCAL = true;\n"
    + "const feat = (k) => !(state.source && state.source.features) || state.source.features[k] !== false;\n"
    + "const selected = () => photos.filter((p) => p._on).map((p) => p.path);\n" + src
    + "\nreturn {initLocal, localLoad, loadRecent, plain, localTime, setLoadOpen, applyLocalLoad, loadSites, get sites() { return sites; }, get v() { return {loadedKey, loadedLabel, loadedAlbum, lastManual, scopeReq, albums, loadingNow}; }};");
  const bodyClasses = new Set(), rows = {cleared: 0, redrawn: 0};
  const doc = {getElementById: (id) => $(id), body: {classList: {add: (c) => bodyClasses.add(c), remove: (c) => bodyClasses.delete(c)}}};
  const page = mk(B, $, api, esc, plural, init, (d) => loads.push(d), () => {}, (a) => a ? "Save again" : "Save", doc,
    (p) => String(p).split("\\").join("/").split("/").pop(), siteText, () => { rows.cleared++; }, () => { rows.redrawn++; },
    {hash: init.hash || "", pathname: "/", search: ""});
  return {page, el, calls, loads, bodyClasses, rows};
}
const S = {state: {source: {kind: "local", name: "Local folders", features: {albums: true, tags: true}}}};
const folderLoad = {photos: [{path: "D:/x/a.jpg"}, {path: "D:/x/b.jpg"}], folders: {},
  loaded: {key: "local:{}", label: "astro", album: null, via: "photos", body: {path_prefix: "D:/x"}}};

test("local start (round 2): no folder list, no albums; previous runs say each folder's state and offer Open", async () => {
  const p = localPanel({"api/recent": {recent: [{id: 3, label: "astro", kind: "folder", scope: {}, loaded_at: "2026-11-18T20:01:02", count: 18, solved: 15, site: true, time: true}]}}, S);
  p.page.initLocal(); await tick(); await tick();
  assert.equal(p.el.localBox.hidden, false);
  assert.ok(!p.calls.some((c) => c[0] === "api/pick" || c[0] === "api/local/albums"), "no drive list, no albums");
  assert.equal(p.el.recentBox.hidden, false);
  assert.match(p.el.recentList.innerHTML, /astro/);
  assert.match(p.el.recentList.innerHTML, /18 photos/);
  assert.match(p.el.recentList.innerHTML, /solved 15 of 18/);
  assert.match(p.el.recentList.innerHTML, /location and time saved/);
  assert.match(p.el.recentList.innerHTML, /data-recent="3"[^>]*>Open</);
  assert.equal(p.el.saveFacet.textContent, "Save");
});

test("Browse with File Explorer: loads the chosen folder; Cancel loads nothing; one load at a time", async () => {
  let answer = Object.assign({root: "D:/x", roots: ["D:/x"]}, folderLoad), during = null, p = null;
  p = localPanel((path_) => {
    if (path_ === "api/pick/native") { during = {self: p.el.pickNative.disabled, typed: p.el.typedGo.disabled}; return answer; }
    return {recent: [], albums: []};
  }, S);
  await p.el.pickNative.onclick(); await tick();
  assert.deepEqual(noSeq(p.calls.find((c) => c[0] === "api/pick/native")[1]), {});
  assert.deepEqual(during, {self: true, typed: true});
  assert.equal(p.el.pickNative.disabled, false);
  assert.equal(p.el.typedGo.disabled, false);
  assert.equal(p.loads.length, 1);
  assert.equal(p.page.v.loadedLabel, "astro");
  assert.deepEqual(p.page.v.lastManual[0], {path_prefix: "D:/x"});
  answer = {cancelled: true};
  await p.el.pickNative.onclick(); await tick();
  assert.equal(p.loads.length, 1, "Cancel loads nothing");
  assert.equal(p.el.localMsg.textContent, "");
});

test("typed path: posts api/pick/use with load, an empty entry asks for a path", async () => {
  const p = localPanel((path_) => path_ === "api/pick/use" ? folderLoad : {recent: [], albums: []}, S);
  p.el.typedPath.value = '  "D:/x"  ';
  await p.el.typedGo.onclick(); await tick(); await tick();
  assert.deepEqual(noSeq(p.calls.find((c) => c[0] === "api/pick/use")[1]), {path: "D:/x", load: true});
  const q = localPanel({}, S);
  q.el.typedPath.value = " ";
  q.el.typedGo.onclick();
  assert.match(q.el.typedMsg.innerHTML, /type a folder path first/);
  assert.equal(q.calls.length, 0);
});

test("recent: Open posts the id and takes over the loaded set", async () => {
  const p = localPanel((path_) => path_ === "api/recent/load" ? Object.assign({note: "1 album item(s) no longer exist and were skipped"}, folderLoad) : {recent: [], albums: []}, S);
  await click(p.el.recentList, "data-recent", {recent: "7"}); await tick(); await tick();
  assert.equal(p.calls[0][0], "api/recent/load"); assert.deepEqual(noSeq(p.calls[0][1]), {id: 7});
  assert.equal(p.loads.length, 1);
  assert.match(p.el.loadinfo ? p.el.loadinfo.innerHTML : "", /no longer exist/);
});



test("errors from local routes show as plain messages (403, 415, the server's own text for 404 and 409)", async () => {
  const mk = (msg) => localPanel((path_) => { if (path_ === "api/pick/use") return new Error(msg); return {recent: [], albums: []}; }, S);
  for (const [msg, want] of [["HTTP 403", /outside the folders you chose/], ["HTTP 415", /not a photo/], ["no such album", /no such album/],
      ["the sidecar img_1.jpg.astro-id.json cannot be read; fix or remove it", /img_1\.jpg\.astro-id\.json/],
      ["that folder is not one you chose", /not one you chose/]]) {
    const p = mk(msg);
    p.el.typedPath.value = "D:/y";
    await p.el.typedGo.onclick(); await tick();
    assert.match(p.el.typedMsg.innerHTML, want, msg);          // U14: the error sits by the typed field it belongs to
    assert.match(p.el.typedMsg.innerHTML, /class="err"/);
    assert.equal(p.el.localMsg.innerHTML, "");
    assert.equal(p.loads.length, 0);
    assert.equal(p.page.v.loadingNow, false);
  }
});

test("A01 (round 2, Ray 2026-12-05 'astro-id is not an organizer'): no album control anywhere in the page", () => {
  for (const gone of ['id="albBox"', 'id="albCreate"', 'id="albList"', "api/local/albums"]) assert.ok(!html.includes(gone), gone);
  const p = localPanel({}, {state: {source: {kind: "local", features: {albums: false, tags: false}}}});
  p.page.initLocal();
  assert.equal(p.el.applyReview.hidden, true, "no tags feature still hides the tag control");
});

test("Facet mode unchanged: inFacet links to Facet unless local; Facet-only blocks carry the facet-only class", () => {
  const src = between("function inFacet(", "document.addEventListener(\"click\"");
  const mk = (LOCAL, bridge) => new Function("LOCAL", "bridge", "esc", "photos", src + "\nreturn inFacet;")(LOCAL, bridge, esc, [{path: "a.jpg", facet_link: "http://f/x"}]);
  assert.match(mk(false, null)("a.jpg", "a.jpg"), /<a href="http:\/\/f\/x"/);
  assert.match(mk(false, {active: true})("a.jpg", "a.jpg"), /<button class="link" data-open="a.jpg">/);
  assert.equal(mk(true, null)("a.jpg", "a.jpg"), "<span>a.jpg</span>");
  for (const id of ["stShowing", "loadFacet", "facetHint", "albumRow", "pickFolder", "albumNote", "s5", "helpFacet"]) {
    const tag = (html.match(new RegExp(`<[^>]*\\bid="${id}"[^>]*>`)) || [])[0];
    assert.ok(tag, `${id} exists`);
    assert.match(tag, /class="[^"]*\bfacet-only\b/, `${id} is facet-only`);
  }
  assert.match(html, /body\.local \.facet-only \{ display:none !important; \}/);
  assert.match(html, /LOCAL = isLocal\(state\);/);
  assert.match(html, /const isLocal = \(st\) => !!\(st && st\.source && st\.source\.kind === "local"\);/);
  const sw = new Function("LOCAL", between("const saveWord", "let bridge") + "return saveWord;");
  assert.equal(sw(false)(false), "Save to Facet");
  assert.equal(sw(false)(true), "Save to Facet again");
});

// ------------------------------------------------ GUI-check fixes (subtask 5, attempt 2) ---
test("recent times are shown in this computer's time zone, not UTC", () => {
  const was = process.env.TZ;
  process.env.TZ = "America/Los_Angeles";
  try {
    const t = localPanel({}, S).page.localTime("2026-11-18T20:01:02Z");
    assert.match(t, /12:01/);
    assert.ok(!/20:01/.test(t));
    assert.equal(localPanel({}, S).page.localTime("garbage"), "garbage");
  } finally { if (was === undefined) delete process.env.TZ; else process.env.TZ = was; }
});

test("the load box is open with nothing loaded and folds to a Change button once something is loaded (D1)", () => {
  const p = localPanel({}, Object.assign({photos: []}, S));
  p.page.initLocal();
  assert.equal(p.el.localBox.hidden, false);
  assert.equal(p.el.changeLoad.hidden, true);
  const q = localPanel({}, Object.assign({photos: [{path: "a"}], loadedKey: "k"}, S));
  q.page.initLocal();
  assert.equal(q.el.localBox.hidden, true);
  assert.equal(q.el.changeLoad.hidden, false);
  assert.equal(q.el.changeLoad.textContent, "Change");
  q.el.changeLoad.onclick();
  assert.equal(q.el.localBox.hidden, false);
  assert.equal(q.el.changeLoad.textContent, "Close");
  q.page.setLoadOpen(false);
  assert.equal(q.el.localBox.hidden, true);
  const e = localPanel({}, Object.assign({photos: [], loadedKey: "k"}, S));   // the server holds an empty set
  e.page.initLocal();
  assert.equal(e.el.localBox.hidden, false);
});

test("a command-line folder loads straight away when nothing is loaded (D3), and not when something is", async () => {
  const st = {state: {source: {kind: "local", features: {}, start: "D:/x"}}};
  const p = localPanel((path_) => path_ === "api/pick/use" ? folderLoad : {recent: [], albums: []}, st);
  p.page.initLocal(); await tick(); await tick(); await tick();
  assert.deepEqual(noSeq(p.calls.find((c) => c[0] === "api/pick/use")[1]), {path: "D:/x", load: true});
  assert.equal(p.loads.length, 1);
  const q = localPanel({"api/pick": {path: null, dirs: [], roots: []}, "api/recent": {recent: []}, "api/local/albums": {albums: []}},
    Object.assign({loadedKey: "k", photos: [{path: "a"}]}, st));
  q.page.initLocal(); await tick(); await tick();
  assert.ok(!q.calls.some((c) => c[0] === "api/pick/use"));
});

// loaded() / resetForLoad() / the setup line, run against stub elements
function loadPanel(extra) {
  const el = {};
  const $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", innerHTML: "", value: "", disabled: false, checked: false,
    tBodies: [{innerHTML: ""}], open: false, setAttribute() {}, addEventListener() {}, focus() {}});
  const src = between("function setupSummary(f, what)", "$(\"showAll\").onclick");
  const mk = new Function("$", "esc", "plural", "saveWord", "document", "S", "B",
    "let photos = [], folders = {}, review = [], toSave = new Set(), timeFit = null, quality = {}, solved = {}, cull = null, openNames = new Set(),"
    + " loadedLabel = 'L', loadedAlbum = null, bridge = null, skyView = {}, rule = null, LOCAL = S.LOCAL, state = {default_rule: {thresholds: {}}}, timeSet = false, unsaved = false, saveClean = false, locPending = 'x', drawPreviewBtn = () => {}, rowState = new Map(), goodOffset = null;\n"
    + "const closeViewer = () => {}, drawRows = () => { S.rows = (S.rows || 0) + 1; };\n"
    + "const solvePoller = {stop() { S.stopped = true; }}, undoMark = new Map(), undoClose = () => {}, drawCull = () => { S.culled = true; };\n"
    + "const drawAuto = () => {}, drawResults = () => {}, drawExport = () => {}, drawLoc = () => {}, drawTime = () => {}, openOnly = () => {}, drawSky = () => {}, postView = () => {}, showSaveCut = () => {}, drawRule = () => {}, srcValue = () => 'jpg', setSolveMode = () => {}, restLabel = () => {}, applyLastRun = () => {}, loadSkips = () => {}, drawSkipInfo = () => {};\n"
    + "const selected = () => photos.filter((p) => p._on).map((p) => p.path);\n"
    + src + "\nreturn {loaded, drawSetupLine, locText, locBadge, resetForLoad, sidecarNote, set(p, f) { photos = p; folders = f || {}; }, get v() { return {timeSet, unsaved, locPending}; }};");
  const S2 = Object.assign({LOCAL: true}, extra || {});
  const page = mk($, esc, plural, (a) => a ? "Save again" : "Save", {querySelector: () => ({checked: true})}, S2, B);
  return {page, el, S: S2};
}
const row = (gps, extra) => Object.assign({path: "D:/x/" + Math.random(), gps: gps ? [32, -116] : [null, null]}, extra || {});

test("X01 (round 2) / G4: a new load resets the photo table, solve status, culling, results and the last export line", () => {
  const p = loadPanel();
  p.el.solveinfo = {textContent: "Done: 3 of 3 solved in 7 s."}; p.el.st3 = {textContent: "3 / 3 solved"};
  p.el.cullinfo = {textContent: "keep 3"}; p.el.photosSum = {textContent: "Photos (5)"};
  p.el.loc = {tBodies: [{innerHTML: "<tr>old</tr>"}]};
  p.page.loaded({photos: [], folders: {}});
  assert.equal(p.el.loc.tBodies[0].innerHTML, "");
  assert.equal(p.el.photosSum.textContent, "Photos");
  assert.equal(p.el.solveinfo.textContent, "");
  assert.equal(p.el.st3.textContent, "");
  assert.equal(p.el.cullinfo.textContent, "");
  assert.equal(p.S.stopped, true);
  assert.equal(p.S.culled, true);
  assert.match(p.el.loadinfo.innerHTML, /No photos in that folder/);
});

test("open message (owner 2026-12-06, 0.3.2): a folder with no saved setup does not say 'its own setup is loaded'", () => {
  const src = between("function openedFolder() {", "\n}") + "\n}";
  const run = (ctx, ph) => {
    const el = {loadinfo: {innerHTML: ""}};
    new Function("$", "esc", "openViewer", "photos", "loadedLabel", "setupCtx", src + "\nopenedFolder();")(
      (id) => el[id], (x) => x, () => {}, ph, "blood moon", ctx);
    return el.loadinfo.innerHTML;
  };
  const none = run({f: null, fcfg: null}, [row(false), row(false)]);
  assert.doesNotMatch(none, /setup is loaded/);
  assert.match(none, /no saved setup yet, so it starts from the defaults \(clock 0\); nothing carried over from the last folder\. Its location is optional: set it in 1\. Folder info if a photo shows the Moon or planets\./);
  assert.doesNotMatch(run({f: null, fcfg: null}, [row(true)]), /Set its location/);
  const saved = {f: {clock_offset: "+1h"}, fcfg: {file: "x", clock_offset: "+1h", site: {lat: 32, lon: -116}}};
  assert.match(run(saved, [row(false)]), /Its saved setup is loaded; nothing carried over/);
  assert.match(run({f: {clock_offset: "+1h"}, fcfg: {file: "x"}}, [row(false)]), /Its saved setup is loaded \(no saved location\);.*Its location is optional: set it in 1\. Folder info/);
});

test("no-GPS wording (owner 2026-12-05, 0.3.1): a folder whose photos carry no GPS says so in plain words, not 'not set yet'", () => {
  const p = loadPanel();
  p.page.loaded({photos: [row(false), row(false)], folders: {}});
  assert.equal(p.page.locBadge().text, "no GPS in these 2 photos", "B-P27: the heading already says optional");
  assert.equal(p.page.locBadge().warn, false, "0.13.0: a site is optional, never a warning");
});

test("the location counts are honest (G6); round 2: the standalone setup line holds hints only, the badges say the setup", () => {
  const p = loadPanel();
  p.page.set([row(true), row(true), row(false)], {a: {site: {name: "Tierra"}, file: "x"}});
  assert.equal(p.page.locText(), "location: 2 of 3 photos");
  p.page.set([row(true), row(true)], {a: {site: {name: "Tierra"}, file: "x"}});
  assert.equal(p.page.locText(), "location: all 2 photos (Tierra)");
  p.page.loaded({photos: [row(true), row(false)], folders: {}});
  assert.equal(p.page.locBadge().text, "1 of 2 have a location");
  assert.doesNotMatch(p.el.folderinfo.innerHTML, /location:/);
  p.page.loaded({photos: [row(false), row(false)], folders: {}});
  assert.match(p.el.folderinfo.innerHTML, /New folder: plate solve it \(time and place are optional\)\./);
});

test("a photo with a damaged sidecar is flagged in the setup line and the results note (G7)", () => {
  const p = loadPanel();
  p.page.loaded({photos: [row(true, {sidecar_problem: "a.jpg.astro-id.json is not valid JSON (damaged)"}), row(true)], folders: {}});
  assert.match(p.el.folderinfo.innerHTML, /1 photo cannot be saved to: a\.jpg\.astro-id\.json is not valid JSON/);
  assert.match(p.page.sidecarNote(), /damaged sidecar/);
});

test("Facet mode: loaded() does not reset or rewrite the setup line (LOCAL false)", () => {
  const p = loadPanel({LOCAL: false});
  p.page.loaded({photos: [row(true)], folders: {a: {site: {name: "S", lat: 1, lon: 2}, file: "f"}}});
  assert.equal(p.S.stopped, undefined);
  assert.match(p.el.folderinfo.innerHTML, /S 1\.000, 2\.000/);
  assert.ok(!/location:/.test(p.el.folderinfo.innerHTML));
});

test("local help variant: Facet help hidden in local mode, help anchors map to the local ids, no Facet wording in it", () => {
  const local = html.slice(html.indexOf('<div id="helpLocal"'), html.indexOf('<div class="row"><button id="helpBack2"'));
  assert.ok(local.length > 500);
  assert.ok(!/facet/i.test(local), "the local help never says Facet");
  for (const id of ["hl-what", "hl-flow", "hl-sliders", "hl-export", "hl-auto", "hl-cull", "hl-undo"]) assert.ok(local.includes(`id="${id}"`), id);
  assert.match(html, /\$\(LOCAL \? anchor\.replace\(\/\^h-\/, "hl-"\) : anchor\)/);
  assert.match(html, /<div id="helpFacet" class="facet-only">/);
});

test("local wording (round 2 storyboard): Export is step 4 and says nothing about Facet", () => {
  const p = localPanel({"api/pick": {path: null, dirs: [], roots: []}, "api/recent": {recent: []}, "api/local/albums": {albums: []}}, S);
  p.page.initLocal();
  assert.equal(p.el.s6.querySelector().firstChild.nodeValue, "3. Export labeled copies ");
  assert.equal(p.el.exNote.textContent, "No new solve; nothing saved changes.");
  assert.match(html, /th\(LOCAL \? "export\.draws" : "export\.burns"/);
  assert.equal(en["export.draws"], "Draws {groups}");
  assert.equal(en["export.burns"], "Burns what <b>4. Sky labels</b> shows: {groups}");
});

test("header mode label is shown in local mode only", () => {
  assert.match(html, /if \(LOCAL\) \{ \$\("modeLabel"\)\.hidden = false;/);
  assert.match(html, /id="modeLabel" class="muted small" hidden/);
});

test("step 1 badge agrees with the setup line when only some photos have a location (B1)", () => {
  const p = loadPanel();
  const f = {a: {site: {name: "Tierra", lat: 1, lon: 2}, file: "x"}};
  p.page.set([row(true), row(true), row(true), row(false), row(false)], f);
  assert.equal(p.page.locBadge().text, "3 of 5 have a location");
  assert.equal(p.page.locBadge().warn, false);   // 0.13.0: an optional site never warns (gui-tester)
  assert.equal(p.page.locText(), "location: 3 of 5 photos");
  p.page.set([row(true), row(true)], f);
  assert.equal(p.page.locBadge().text, "Tierra · all 2 photos");
});

test("an empty load clears the step 2 badge with the rest (B2)", () => {
  const p = loadPanel();
  p.el.st2 = {textContent: "+2559d11h08m ±15 min", className: "st warn"};
  p.page.loaded({photos: [], folders: {}});
  assert.equal(p.el.st2.textContent, "");
});

test("markup (round 2): Browse first, then previous runs; typed path folded at the bottom; no folder list, no albums", () => {
  const box = between('<div id="localBox"', '<div class="row facet-only" id="albumRow">');
  for (const gone of ['id="crumbs"', 'id="pickList"', 'id="pickUse"', "This computer", 'id="albBox"']) assert.ok(!box.includes(gone), gone);
  const at = (needle) => { const i = box.indexOf(needle); assert.ok(i >= 0, needle); return i; };
  assert.ok(at('id="pickNative"') < at('id="recentBox"'));
  assert.ok(at('id="recentBox"') < at('id="typedBox"'));
  assert.match(box, /Previous runs/);
  assert.match(box, /<details class="sub" id="typedBox">/);
});

test("saved locations: listed on start, one click fills the box and previews, x removes", async () => {
  let list = [{name: "Dark site", lat: 32.6, lon: -116.3, elev_m: 1100}, {name: "Yard", lat: 1, lon: 2}];
  const p = localPanel((path_, body) => {
    if (path_ === "api/local/sites") { if (body) list = list.filter((s) => s.name !== body.name); return {sites: list}; }
    return {recent: [], albums: []};
  }, S);
  let previews = 0;
  p.el.locCheck = {onclick: () => { previews++; }};
  p.page.initLocal(); await tick(); await tick();
  assert.equal(p.el.siteList.hidden, false);
  assert.match(p.el.siteList.innerHTML, /Dark site/);
  assert.match(p.el.siteList.innerHTML, /data-unsite="1"/);
  await click(p.el.siteList, "data-site", {site: "0"});
  assert.equal(p.el.locText.value, "32.6, -116.3, 1100");
  assert.equal(p.el.locName.value, "Dark site");
  assert.equal(previews, 1, "a click previews; nothing is saved without Save location");
  await click(p.el.siteList, "data-unsite", {unsite: "1"}); await tick();
  assert.deepEqual(p.calls.at(-1), ["api/local/sites", {action: "remove", name: "Yard"}]);
  assert.deepEqual(p.page.sites.map((s) => s.name), ["Dark site"]);
  list = [];
  await p.page.loadSites();
  assert.equal(p.el.siteList.hidden, true);
});

test("markup: location Preview and Save location; offset placeholder 0; camera clock; photo GPS offer", () => {
  // 0.13.0: steps 1 and 2 are one optional box, 1. Folder info (closed: never opened by the page by itself)
  const loc = between('<details class="step" id="s1">', '<div id="s2" class="fsub">');
  assert.match(html, /<summary>1\. <span data-i18n="step1\.title">Folder info<\/span> <span class="muted small wide" data-i18n="step1\.optional">\(optional: only for the Moon and planets\)<\/span><span class="muted small narrow" data-i18n="step1\.optional_short">\(optional\)<\/span>/);
  assert.match(loc, /id="folderNotes"/);
  assert.match(loc, /id="locCheck"[^>]*>Preview</);
  assert.match(loc, /id="locApply"[^>]*>Save location</);
  assert.match(loc, /id="photoGps" hidden/);
  assert.match(loc, /id="siteList" hidden/);
  const time = between('<div id="s2" class="fsub">', '<details class="step" id="s3">');
  assert.match(time, /id="offset" size="13" placeholder="0" hidden/);
  // owner 2026-12-16: one table (camera, your correction, sky fine-tune, used); the camera clock behind a link
  for (const k of ["step2.row_camera", "step2.row_yours", "step2.row_auto", "step2.row_used"]) assert.match(time, new RegExp(`data-i18n="${k}"`));
  assert.match(time, /name="corrMode" value="real" id="modeReal" checked/);
  assert.match(time, /type="datetime-local" id="realTime"/);
  assert.match(time, /id="camOpen"[^>]*>Don't know the real time\? Read the camera's clock now</);
  assert.match(time, /<div id="camBox" hidden>[\s\S]*type="datetime-local" id="camNow"[\s\S]*id="camCompute"[^>]*>Compute offset</);
  assert.ok(!/offset_help/.test(time), "the long offset help is gone (its example is in Help)");
  assert.ok(!/if \(!\$\("locText"\)\.value\) \$\("locText"\)\.value = siteText\(last\)/.test(html), "a remembered site is never filled in by itself");
});

// ---- GUI-path round 1 (gate 3, 2026-11-22): the load race and the old folder's rows (I8, I9) ---
const deferred = () => { let ok, no; const pr = new Promise((a, b) => { ok = a; no = b; }); return Object.assign(pr, {ok, no}); };
const loadOf = (label, n) => ({photos: Array.from({length: n}, (_, i) => ({path: `D:/${label}/${i}.jpg`})), folders: {},
  loaded: {key: "local:" + label, label, album: null, via: "photos", body: {path_prefix: "D:/" + label}}});

test("I8: a load that waits clears the old folder's rows and dims the page at once; the answer undims it", async () => {
  const gate = deferred();
  const p = localPanel((path_) => path_ === "api/pick/use" ? gate : {recent: [], albums: []}, S);
  p.el.typedPath.value = "D:/B";
  p.el.typedGo.onclick(); await tick();
  assert.equal(p.rows.cleared, 1, "the old rows were cleared when the load started");
  assert.ok(p.bodyClasses.has("loading"), "dimmed while it waits");
  assert.equal(p.el.typedMsg.textContent, "loading...");
  gate.ok(loadOf("B", 3)); await tick(); await tick();
  assert.ok(!p.bodyClasses.has("loading"));
  assert.equal(p.loads.length, 1);
});

test("I8: a failed load puts the folder that is still loaded back", async () => {
  const p = localPanel((path_) => path_ === "api/pick/use" ? new Error("no such folder: D:/y") : {recent: [], albums: []}, S);
  p.el.typedPath.value = "D:/y";
  await p.el.typedGo.onclick(); await tick();
  assert.equal(p.rows.cleared, 1); assert.equal(p.rows.redrawn, 1);
  assert.ok(!p.bodyClasses.has("loading"));
  assert.match(p.el.typedMsg.innerHTML, /no such folder/);
});

test("I9: two quick loads, answers out of order: the last click wins and the older answer is dropped", async () => {
  const a = deferred(), b = deferred();
  const p = localPanel((path_, body) => path_ === "api/pick/use" ? (body.path === "D:/A" ? a : b) : {recent: [], albums: []}, S);
  p.el.typedPath.value = "D:/A"; p.el.typedGo.onclick();
  p.el.typedPath.value = "D:/B"; p.el.typedGo.onclick(); await tick();
  b.ok(loadOf("B", 3)); await tick(); await tick();
  assert.equal(p.loads.length, 1); assert.equal(p.loads[0].loaded.label, "B");
  assert.equal(p.page.v.loadingNow, false);
  a.ok(loadOf("A", 2)); await tick(); await tick();                    // the older answer comes late: ignored
  assert.equal(p.loads.length, 1, "A's late answer is not applied");
  assert.equal(p.page.v.loadedLabel, "B");
  assert.equal(p.page.v.loadingNow, false);
});

test("I9: the older load answers last with an error: it does not replace B with a message or undim twice", async () => {
  const a = deferred(), b = deferred();
  const p = localPanel((path_, body) => path_ === "api/pick/use" ? (body.path === "D:/A" ? a : b) : {recent: [], albums: []}, S);
  p.el.typedPath.value = "D:/A"; p.el.typedGo.onclick();
  p.el.typedPath.value = "D:/B"; p.el.typedGo.onclick(); await tick();
  b.ok(loadOf("B", 1)); await tick(); await tick();
  a.no(new Error("late failure")); await tick(); await tick();
  assert.equal(p.el.typedMsg.innerHTML, "", "the stale error is not shown");
  assert.equal(p.rows.redrawn, 0);
});

// ---- GUI-path round 1: the location box and scope, the time badge, unsaved results, the reserved results rows ---
test("I8 (gate 12a, 14a): a new load clears the location box, name, preview and the 'For' scope of the folder before", () => {
  const p = loadPanel();
  p.el.locText = {value: "32.6064, -116.3239, 1100"};
  p.el.locName = {value: "Tierra del Sol"}; p.el.locOverwrite = {checked: true}; p.el.locConfirm = {hidden: false};
  p.el.locScope = {innerHTML: "<option>folder nightB (3 photos)</option>", value: "folder:D:/nightB"};
  p.page.loaded({photos: [row(false)], folders: {}});
  assert.equal(p.el.locText.value, "");
  assert.equal(p.el.locName.value, "");
  assert.equal(p.el.locOverwrite.checked, false);
  assert.equal(p.el.locConfirm.hidden, true);
  assert.equal(p.el.locScope.innerHTML, "", "empty, so the scope falls back to its first option (the album, else the folder)");
  assert.equal(p.page.v.locPending, null);
});

test("U3 (gate 10): standalone shows no 'About the loaded set' line; Facet mode still does", () => {
  const p = loadPanel();
  p.page.loaded({photos: [row(true)], folders: {}});
  assert.equal((p.el.loadedName || {}).textContent || "", "");
  const f = loadPanel({LOCAL: false});
  f.page.loaded({photos: [row(true)], folders: {}});
  assert.match(f.el.loadedName.textContent, /About the loaded set: L · 1 photo/);
});

function timePanel(local) {
  const el = {};
  const $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", className: "", title: "", value: ""});
  const src = between("function drawTime(f)", "/* Auto: only");
  const mk = new Function("$", "S", "B", "let photos = S.photos, timeFit = null, timeSet = false, LOCAL = S.LOCAL, goodOffset = null; const srcValue = () => \"jpg\", flushSetup = () => {};\n" + src
    + "\nreturn {drawTime, set tf(x) { timeFit = x; }, get timeSet() { return timeSet; }};");
  return {page: mk($, {photos: [{}], LOCAL: local}, B), el};
}
test("T01 decision Ray 2026-11-20 and 2026-12-05: a new folder's time offset is 0 (camera clock right), never 'not set yet'", () => {
  const t = timePanel(true);
  t.el.offset = {value: ""}; t.el.tol = {value: "15"};
  t.page.drawTime();                                     // straight after a load reset (what loaded() calls first)
  assert.equal(t.el.st2.textContent, "camera clock right ±15 min · JPG");
  t.page.drawTime({});                                   // loaded: the folder has no clock_offset
  assert.equal(t.el.st2.textContent, "camera clock right ±15 min · JPG");
  assert.equal(t.page.timeSet, true);
  t.page.drawTime();                                     // after a solve: the same
  assert.equal(t.el.st2.textContent, "camera clock right ±15 min · JPG");
  t.el.offset.value = "+1h"; t.page.drawTime({clock_offset: "+1h"});
  assert.match(t.el.st2.textContent, /^\+1h ±15 min/);
});
test("U7: Facet mode keeps its old reading of drawTime() with no argument", () => {
  const t = timePanel(false);
  t.el.offset = {value: ""}; t.el.tol = {value: "15"};
  t.page.drawTime();
  assert.equal(t.el.st2.textContent, "camera clock right ±15 min");
});
test("U7 (gate 3): the horizon hint also shows in the step 2 badge (and its tooltip), and goes with the right clock", () => {
  const t = timePanel(true);
  t.el.offset = {value: "+1d"}; t.el.tol = {value: "15"};
  t.page.tf = {sky_below: 1};
  t.page.drawTime({clock_offset: "+1d"});
  assert.match(t.el.st2.textContent, /sky was below the horizon/);
  assert.match(t.el.st2.className, /warn/);
  assert.match(t.el.st2.title, /probably wrong/);
  t.page.tf = {sky_below: 0};
  t.page.drawTime();
  assert.doesNotMatch(t.el.st2.textContent, /below the horizon/);
  assert.equal(t.el.st2.title, "");
});
test("U7 (gate 3): drawAuto puts the hint in step 4 in standalone, nothing in Facet mode", () => {
  const run = (local, tf) => {
    const el = {}; const $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", innerHTML: "", value: ""});
    const src = between("function drawAuto()", "$(\"autoApply\").onclick");
    const mk = new Function("$", "esc", "plural", "tf0", "LOCAL", "let timeFit = tf0;\n" + src + "\nreturn drawAuto;");
    mk($, esc, plural, tf, local)();
    return el;
  };
  assert.match(run(true, {sky_below: 2, frames: 0}).belowHint.textContent, /sky was below the horizon .*Set the offset in 1\. Folder info \(Time\)/);
  assert.equal(run(true, {sky_below: 0, frames: 0}).belowHint.textContent, "");
  assert.equal(run(false, {sky_below: 2, frames: 0}).belowHint.textContent, "");
});

test("brief 'Dirty': standalone warns before a reload while solved results are unsaved; Facet mode never does", () => {
  const src = between('window.addEventListener("beforeunload"', "let toSave");
  const run = (LOCAL, unsaved) => {
    let handler, prevented = false, rv;
    new Function("window", "LOCAL", "unsaved", src)({addEventListener: (n, h) => { assert.equal(n, "beforeunload"); handler = h; }}, LOCAL, unsaved);
    handler({preventDefault() { prevented = true; }, set returnValue(v) { rv = v; }});
    return prevented && rv === "";
  };
  assert.equal(run(true, true), true);
  assert.equal(run(true, false), false);
  assert.equal(run(false, true), false);
  assert.match(html, /unsaved = LOCAL && review\.length > 0;/, "set when a solve ends");
  assert.match(html, /if \(d\.photos\) \{ \$\("applyReview"\)\.disabled = false; unsaved = false; \}/, "cleared by a save");
  assert.match(html, /if \(LOCAL\) \{ resetForLoad\(\); unsaved = false; \}\r?\n  saveClean = false;/, "cleared by a load");
});

test("F4: step 4 opens with the solve and holds rows of the final height; step 3 stays open when the results arrive", () => {
  const el = {}; const $ = (id) => (el[id] = el[id] || {open: false, textContent: "", tBodies: [{innerHTML: ""}]});
  const src = between("function reserveResults(n)", "/* The engine reports");
  const run = (n, review) => new Function("$", "review", src + "\nreserveResults(" + n + ");")($, review);
  run(2, []);
  assert.equal(el.s4.open, true);
  assert.equal((el.results.tBodies[0].innerHTML.match(/<tr class="skel">/g) || []).length, 2);
  run(500, []);
  assert.equal((el.results.tBodies[0].innerHTML.match(/<tr class="skel">/g) || []).length, 8, "capped");
  el.results.tBodies[0].innerHTML = "keep";
  run(2, [{}]);                                          // a second solve keeps the earlier results in place
  assert.equal(el.results.tBodies[0].innerHTML, "keep");
  const poll = between("if (d.done) { quality = d.done.quality", "return false;");
  assert.match(poll, /if \(LOCAL\) \$\("s4"\)\.open = true; else openOnly\(4\);/, "Facet still folds to step 4; standalone does not fold step 3");
});

test("U18/U16 (gate D0): the standalone page knows its mode before api/state answers (body.local from the server)", () => {
  const init = between("async function init()", "async function restoreLoaded");
  assert.match(init, /document\.body\.classList\.contains\("local"\)\) \{ LOCAL = true; localWords\(\); \}/);
  assert.ok(init.indexOf("localWords()") < init.indexOf("await api"), "before the first await");
});

test("F2/D6 (gate 4): after a save Save rests (outline, off), the status says Saved N photos and the count is said once", () => {
  assert.match(html, /const clean = LOCAL && saveClean;/);
  assert.match(html, /\$\("saveFacet"\)\.className = clean \? "secondary" : "";/);
  assert.match(html, /\$\("saveCount"\)\.textContent = review\.length && !clean \?/);
  assert.match(html, /LOCAL && saveClean \? t\("results\.saved_local", \{n: savedN\}\)/);
  assert.equal(t("results.saved_local", {n: 2}), "Saved 2 photos.");
  assert.match(html, /if \(d\.photos\) \{ saveClean = true; savedN = d\.photos; drawResults\(\); \}/);
  for (const handler of ['$("saveScore").oninput = () => { saveClean = false;', "saveClean = false;\n    $(\"resAll\")"])
    assert.ok(html.replace(/\r/g, "").includes(handler), handler);
});

test("D6 (gate 4): Preview is outline until the location box has text; Plate solve stays the one filled action", () => {
  assert.match(html, /\$\("locCheck"\)\.className = LOCAL && !\$\("locText"\)\.value\.trim\(\) \? "secondary" : "";/);
  assert.match(html, /\$\("locText"\)\.addEventListener\("input", \(\) => \{ pickedName = null; drawPreviewBtn\(\); \}\)/);
});

test("F2 (round 2): Browse is the one filled button until a folder is loaded; every Open is outline", async () => {
  const run = async (recent, photos) => {
    const p = localPanel({"api/recent": {recent}}, Object.assign({photos}, S));
    await p.page.loadRecent(); return p;
  };
  const two = [{id: 1, label: "a", kind: "folder", loaded_at: "2026-11-18T20:01:02Z", count: 2}, {id: 2, label: "b", kind: "folder", loaded_at: "2026-11-18T20:01:02Z", count: 3}];
  let p = await run(two, []);
  assert.equal(p.el.pickNative.className, "big");
  assert.match(p.el.recentList.innerHTML, /<button class="secondary" data-recent="1"[^>]*>Open<\/button>/);
  assert.match(p.el.recentList.innerHTML, /<button class="secondary" data-recent="2"/);
  p = await run(two, [{path: "D:/x/a.jpg"}]);
  assert.equal(p.el.pickNative.className, "big secondary");
});

test("U18 (gate 4): the last step is titled Culling, not 'Culling (low priority)'", () => {
  assert.match(html, /<summary><span data-i18n="cull\.title">Culling<\/span> <span class="st" id="st7">/);
  assert.doesNotMatch(html, /low priority/);
});

test("I9/I16: every standalone load carries its number, and an answer the server marks stale is not applied", async () => {
  const p = localPanel((path_) => path_ === "api/pick/use" ? {stale: true} : {recent: [], albums: []}, S);
  p.el.typedPath.value = "D:/A";
  await p.el.typedGo.onclick(); await tick();
  assert.ok(p.calls.find((c) => c[0] === "api/pick/use")[1].seq > 1e12);
  assert.equal(p.loads.length, 0, "a stale answer loads nothing");
  assert.match(html, /api\("api\/pick\/native", \{seq: mine\}\)/);
  assert.match(html, /if \(LOCAL\) body = Object\.assign\(\{seq: mine\}, body\);/);
});

test("U3 (round2b): standalone has no bare 'setup saved' line above the setup line; Facet mode keeps its note", () => {
  assert.equal((html.match(/LOCAL \? "" : t\("setup\.saved_dot"\)/g) || []).length, 2);
  assert.equal(en["setup.saved_dot"], "· setup saved");
  assert.doesNotMatch(html, /\(LOCAL \? "" : "· "\) \+ "setup saved"/);
});

test("I9/I16: a stale answer never hangs the page: loading clears, the old folder is back, the server's held set is shown", async () => {
  const p = localPanel((path_) => path_ === "api/pick/use" ? {stale: true}
    : path_ === "api/loaded" ? Object.assign({}, loadOf("H", 2)) : {recent: [], albums: []}, S);
  p.el.typedPath.value = "D:/A";
  await p.el.typedGo.onclick(); await tick(); await tick();
  assert.ok(!p.bodyClasses.has("loading"), "no dimmed page left behind");
  assert.equal(p.page.v.loadingNow, false);
  assert.equal(p.page.v.loadedLabel, "H", "what the server holds is what the page shows");
  assert.equal(p.rows.redrawn, 1);
});

test("I9: Open on a previous run rests while the File Explorer window is open (it holds the server's load lock)", async () => {
  const gate = deferred();
  const p = localPanel((path_) => path_ === "api/pick/native" ? gate : {recent: [], albums: []}, S);
  p.el.pickNative.onclick(); await tick();
  assert.ok(p.bodyClasses.has("native"));
  await click(p.el.recentList, "data-recent", {recent: "7"}); await tick();
  assert.ok(!p.calls.some((c) => c[0] === "api/recent/load"));
  gate.ok({cancelled: true}); await tick(); await tick();
  assert.ok(!p.bodyClasses.has("native"));
});

test("U7 (round3): after a save the step 4 badge says saved, not 'not saved'", () => {
  assert.match(html, /\(saveClean \? t\("solve\.n_saved", \{n: savedN\}\) : t\("rows\.not_saved"\)\)/);
  assert.equal(t("solve.n_saved", {n: 3}), "3 saved");
});

test("H03 (round 2): previous runs name each folder as 'parent › name' with the full path on hover", async () => {
  const p = localPanel({"api/recent": {recent: [
    {id: 1, label: "astro", kind: "folder", scope: {path_prefix: "D:/Photos/night-a/astro"}, loaded_at: "2026-11-18T20:01:02Z", count: 3},
    {id: 2, label: "astro", kind: "folder", scope: {path_prefix: "D:\\Photos\\night-b\\astro\\"}, loaded_at: "2026-11-18T20:01:02Z", count: 3}]}}, S);
  await p.page.loadRecent();
  assert.match(p.el.recentList.innerHTML, /night-a › astro/);
  assert.match(p.el.recentList.innerHTML, /night-b › astro/);
  assert.match(p.el.recentList.innerHTML, /title="D:\/Photos\/night-a\/astro"/);
});

test("P01 (round 2): a folder that is gone says so and offers Remove instead of Open", async () => {
  const p = localPanel((path_, body) => path_ === "api/recent/remove" ? {recent: []}
    : {recent: [{id: 4, label: "old", kind: "folder", scope: {path_prefix: "D:/x/old"}, loaded_at: "2026-11-18T20:01:02Z", count: 0, missing: true}]}, S);
  await p.page.loadRecent();
  assert.match(p.el.recentList.innerHTML, /folder not found \(moved\?\)/);
  assert.doesNotMatch(p.el.recentList.innerHTML, /data-recent=/);
  await click(p.el.recentList, "data-forget", {forget: "4"}); await tick(); await tick();
  assert.deepEqual(p.calls.find((c) => c[0] === "api/recent/remove")[1], {id: 4});
});

test("n-lifecycle: F5 after astro-id was restarted reopens the folder the address names", async () => {
  const p = localPanel((path_) => path_ === "api/pick/use" ? folderLoad : {recent: []}, Object.assign({hash: "#folder=" + encodeURIComponent("D:/x")}, S));
  p.page.initLocal(); await tick(); await tick(); await tick();
  assert.deepEqual(noSeq(p.calls.find((c) => c[0] === "api/pick/use")[1]), {path: "D:/x", load: true});
  const q = localPanel({"api/recent": {recent: []}}, Object.assign({hash: "#folder=" + encodeURIComponent("D:/x"), loadedKey: "k", photos: [{path: "a"}]}, S));
  q.page.initLocal(); await tick();
  assert.ok(!q.calls.some((c) => c[0] === "api/pick/use"), "the server still holds it: nothing to reopen");
});

test("U01 (round 2): after Undo the standalone page says to plate solve again, never 'Save writes them again'; Undo covers the folder", () => {
  const src = between("function undoDone(d)", "function undoPaths(scope)");
  const mk = (LOCAL) => new Function("LOCAL", "plural", "saveWord", "$", "undoParts", "undoKept",
    src + "\nreturn {undoDone, undoScope};")(LOCAL, plural, () => "Save to Facet", () => ({checked: false}), () => "3 object tags", () => "");
  assert.equal(mk(true).undoDone({photos: 2}), "Removed 3 object tags from 2 photos. Plate solve again to label them.");
  assert.equal(mk(true).undoScope(), "all");
  assert.match(mk(false).undoDone({photos: 2}), /Save to Facet writes them again/);
  assert.equal(mk(false).undoScope(), "ticked");
});

test("L01 (round 2): the location wait says checking (0.15.1: no elevation lookup); a swapped lat/lon gets a hint; Enter previews and saves", () => {
  const swapHint = new Function("esc", between("function swapHint(text, msg)", '$("locText").addEventListener') + "\nreturn swapHint;")(esc);
  assert.match(swapHint("-116.3239, 32.6064", "latitude out of range"), /Latitude comes first: did you mean 32\.6064, -116\.3239\?/);
  assert.equal(swapHint("32.6, -116.3", "latitude out of range"), "");
  // 0.15.1 (B-P24): no elevation lookup on the internet any more, so the wait is a plain check
  assert.match(html, /\$\("locMsg"\)\.textContent = t\("step1\.checking"\);/);
  assert.ok(!html.includes("looking_elev") && !("step1.looking_elev" in en));
  assert.match(html, /\$\("locText"\)\.addEventListener\("keydown", \(e\) => \{ if \(e\.key === "Enter" && LOCAL\)/);
});

test("K01 (round 2): the Culling rule uses plain words and the badge says keep · review · reject (standalone only)", () => {
  const w = new Function(between("const RULE_WORDS", "const STEPS") +"\nreturn {RULE_WORDS, THRESH_WORDS};")();
  assert.equal(t(w.RULE_WORDS.stars), "Star count");
  assert.match(t(w.THRESH_WORDS.stars_min), /reject below this many stars/);
  assert.match(html, /\$\("st7"\)\.textContent = LOCAL \? counts :/);
  assert.equal(t("cull.counts", {keep: 1, review: 2, reject: 3}), "keep 1 · review 2 · reject 3");
});

test("C01 (round 2): Apply tag says in a sentence what was tagged and why unsolved frames were left alone", () => {
  assert.match(EN, /did not solve, so nothing is saved for/);
  assert.match(EN, /No frame is flagged review or reject, so nothing was tagged\./);
});

test("T04 (round 2): Compute offset with the box still at this computer's time asks for the camera's time", () => {
  assert.match(EN, /that is this computer's time: type the date and time the camera shows, then Compute/);
});

test("address decision 2026-12-05: F5 memory is kept by the server (api/local/at), the address stays the bare port", async () => {
  const src = between("let atNow = null;", "function atMemo") + between("function atMemo()", 'state.at) || "";') + 'state.at) || "";\n}\n' + between("function setHash(path)", "function openViewer");
  const calls = [], urls = [];
  const mk = (hash, nav, at, back) => new Function("B", "heldPrefix", "api", "location", "history", "performance", "state", "TAB_BACK", src + "\nreturn {setHash, atMemo};")(
    {photoHash: (p, d) => `#folder=${d}` + (p ? `&photo=${p}` : "")}, () => "D:/x", async (p, b) => { calls.push([p, b]); return {ok: true}; },
    {hash, pathname: "/", search: ""}, {replaceState: (a, b, u) => urls.push(u)}, {getEntriesByType: () => [{type: nav}]}, {at}, !!back);
  assert.equal(mk("", "navigate", "#folder=D:/x").atMemo(), "", "a fresh open never reopens by itself");
  assert.equal(mk("", "reload", "#folder=D:/x").atMemo(), "#folder=D:/x", "F5 (also after a restart) uses the server's memory");
  // #18 R2-11: F5 on the browser's error page (astro-id was down) counts as "navigate"; the tab's name says it is F5
  assert.equal(mk("", "navigate", "#folder=D:/x", true).atMemo(), "#folder=D:/x", "R2-11: the same tab after the error page");
  assert.match(html, /const TAB_BACK = !NONCE && \/\^astro-id-tab-\/\.test\(window\.name\);\r?\nconst TAB = /, "read before this load names the tab");
  const f = mk("#folder=old", "navigate", "");
  assert.equal(f.atMemo(), "#folder=old", "an older page's address is still read");
  f.setHash("D:/x/a.jpg");
  assert.deepEqual(calls, [["api/local/at", {at: "#folder=D:/x&photo=D:/x/a.jpg"}]]);
  assert.deepEqual(urls, ["/"], "the hash is cleared: the browser shows the bare port");
  assert.equal(f.atMemo(), "#folder=D:/x&photo=D:/x/a.jpg");
});

test("D01 / n-lifecycle (round 2): while astro-id is not answering, the solve poll says so in standalone words and keeps asking", () => {
  const src = between("async function poll() {", "if (sent !== after)");
  assert.match(src, /if \(LOCAL && e\.stale\) \{ \$\("solveinfo"\)\.textContent = tx\(B\.STALE_LOCAL\); solveDown\(true\); return true; \}/);
  assert.ok(src.indexOf("LOCAL && e.stale") < src.indexOf('$("st3").textContent = t("solve.error_badge")'), "before the poll gives up");
});

// B-P18: the page's api() run against a scripted fetch. A refused fetch counts toward "stale" in bridge.js (shared
// by the solve poll and the thumbnails), so a restart that outlasts one poll, or thumbnails loading as it stops,
// made the standalone page stop every poller for good: stuck on "not answering" until F5.
function apiPage(local, answers) {
  const el = {};
  const $ = (id) => (el[id] = el[id] || {textContent: "", innerHTML: "", disabled: false});
  const stopped = [], classes = new Set(), versions = [];
  const poller = (n) => ({stop() { stopped.push(n); }});
  const body = {classList: {add: (c) => classes.add(c), remove: (c) => classes.delete(c)}};
  let i = 0;
  const API = B.makeApi(async () => { const a = answers[i++]; if (a === "down") throw new TypeError("Failed to fetch");
    return {ok: true, status: 200, json: async () => a}; }, local ? "" : "nonce", local ? "astro-id-tab-x" : "");
  const src = between("let serverStale = false;", "/* Self-update.");
  const mk = new Function("B", "$", "API", "LOCAL", "esc", "document", "checkVersion", "solvePoller", "exPoller", "waitPoller", "failPoller",
    src + "\nreturn {api, markStale, get stale() { return serverStale; }};");
  const page = mk(B, $, API, local, esc, {body, getElementById: () => null}, () => versions.push(1),
    poller("solve"), poller("export"), poller("wait"), poller("fail"));
  return {page, el, stopped, classes};
}

test("B-P18: standalone, astro-id stopped then started again: the page says so, keeps every poll, and clears it when astro-id answers", async () => {
  const p = apiPage(true, ["down", "down", "down", {running: false}]);
  for (let k = 0; k < 3; k++) await assert.rejects(p.page.api("api/thumb?size=96&path=a"));   // thumbnails and polls alike
  assert.deepEqual(p.stopped, [], "no poller is stopped: the next poll notices the restarted server");
  assert.equal(p.page.stale, false, "the page is not marked dead");
  assert.match(p.el.facet.innerHTML, /astro-id is not answering: it was stopped or closed/);
  assert.ok(p.classes.has("stale"));
  assert.deepEqual(await p.page.api("api/job?after=0"), {running: false});
  assert.equal(p.el.facet.innerHTML, "", "astro-id answers again: the note goes");
  assert.ok(!p.classes.has("stale"));
});

test("B-P18 (review): a markStale while astro-id was down is not undone when a call answers again", async () => {
  const p = apiPage(true, ["down", "down", {ok: 1}]);
  for (let k = 0; k < 2; k++) await assert.rejects(p.page.api("api/job?after=0"));
  p.page.markStale("Astro did not come back after updating", "");   // e.g. B.UPDATE_LOST from the self-update path
  await p.page.api("api/local/tab", {});
  assert.match(p.el.facet.innerHTML, /did not come back/, "the dead-page words stay");
  assert.ok(p.classes.has("stale"));
});

test("B-P18: in Facet the panel is still dead after two failed fetches (the add-on restarted: close and reopen the panel)", async () => {
  const p = apiPage(false, ["down", "down"]);
  await assert.rejects(p.page.api("api/job?after=0"));
  await assert.rejects(p.page.api("api/job?after=0"));
  assert.deepEqual(p.stopped, ["solve", "export", "wait", "fail"]);
  assert.equal(p.page.stale, true);
});

test("n-lifecycle (address decision 2026-12-05): F5 after a restart of 'astro-id serve <folder>' reopens the folder the page was on, not the start folder", async () => {
  const S2 = {state: {source: {kind: "local", name: "Local folders", features: {albums: true, tags: true}, start: "D:/top"}}};
  const p = localPanel((path_) => path_ === "api/pick/use" ? folderLoad : {recent: []}, Object.assign({hash: "#folder=" + encodeURIComponent("D:/top/night")}, S2));
  p.page.initLocal(); await tick(); await tick(); await tick();
  const loads = p.calls.filter((c) => c[0] === "api/pick/use").map((c) => c[1].path);
  assert.deepEqual(loads, ["D:/top/night"]);
});

test("G01 (round 2): the photos' own GPS is offered in plain words, the badge says so, and the overwrite box is hidden in standalone", () => {
  assert.match(html, /\$\("photoGps"\)\.textContent = t\(LOCAL \? "step1\.use_own_gps"/);
  assert.equal(t("step1.use_own_gps", {lat: 1, lon: 2, n: 3}), "Use the photos' own GPS: 1, 2 (3 photos)");
  assert.match(EN, /their own GPS: use it/);
  assert.match(html, /body\.local #locOverwriteRow[^{]*\{ display:none !important; \}/);
});

test("R2-06 (bug hunt 2): a subfolder with only a setup is called 'set up', not 'solved'; the other subfolders are named too", () => {
  const src = between("const solvedSubs = subs.filter", "const exportLine");
  const f = new Function("photos", "c", "esc", "plural", src.replace(/^const solvedSubs/, "const subs = c.subs || [];\nconst solvedSubs") + "\nreturn subLine;");
  const subs = [{name: "astro", path: "D:/n/astro", count: 5, setup: true, solved: 0}, {name: "phone", path: "D:/n/phone", count: 3}];
  const line = f([{path: "D:/n/a.jpg"}], {subs, f: null}, esc, plural);
  assert.match(line, /The night set up here is in the subfolder <b>astro<\/b>/);
  assert.doesNotMatch(line, /solved night/);
  assert.match(line, /phone/);
  const solved = f([{path: "D:/n/a.jpg"}], {subs: [{...subs[0], solved: 5}], f: null}, esc, plural);
  assert.match(solved, /The solved night is in the subfolder <b>astro<\/b>/);
});

test("D01 (bug hunt 2, partly): errors in the load box use the standalone words when astro-id is not answering", () => {
  const src = between("const plain = (e)", "const errHtml");
  const plainFn = new Function("BARE", "B", "LOCAL", src + "\nreturn plain;")({}, {STALE: "facet words", UPDATE_LOST: "lost", STALE_LOCAL: "local words"}, true);
  assert.equal(plainFn(new Error("facet words")), "local words");
  assert.equal(plainFn(new Error("HTTP 404")), "HTTP 404");
});

test("R2-16 / P01 (bug hunt 2): an Export folder gets no 'New folder' line; a missing single photo is called a photo", () => {
  assert.match(html, /fresh && photos\.length && !c\.exportFolder \?/);
  assert.match(html, /r\.missing\) return r\.photo \? t\("recent\.photo_missing"\)/);
  assert.match(en["recent.photo_missing"], /^photo not found \(moved\?\)/);
});

test("H02 (bug hunt 2, partly): a subfolder whose photos are further down says how many lie below it", () => {
  const end = '" · " + t("sub.set_up") : ""}`';
  const line = between("const subWord = (x) =>", end) + end;
  const subWord = new Function("plural", "return " + line.replace("const subWord = ", "") + ";")(plural);
  assert.equal(subWord({count: 0, below: 4}), "4 photos further down");
  assert.equal(subWord({count: 3, solved: 2}), "3 photos · solved 2");
});

test("R2-05 (bug hunt 2, owner default 2026-12-05): after Stop, Plate solve finishes the rest and keeps the saved rows", () => {
  const src = between('$("solve").onclick = async () => {', "function reserveResults");
  assert.match(src, /const rest = LOCAL \? body\.paths\.filter\(\(p\) => !savedPath\(p\)\) : body\.paths;/);
  assert.match(src, /if \(LOCAL && restOnly && rest\.length && rest\.length < body\.paths\.length\) body\.paths = rest;/);
  const lbl = between("function restLabel()", "function savedPath");
  assert.match(lbl, /t\("solve\.rest", \{n: left\}\)/);
  assert.equal(t("solve.rest", {n: 1}), "Solve the 1 photo left");
});

test("R2-05 / R2-14 (bug hunt 2): a stopped or lost run offers 'Solve the N left'; 'all saved' never sits above 'not saved'", () => {
  const src = between("function solveEnded(d)", "/* ------------------------------------------------ standalone: the photo viewer");
  assert.match(src, /if \(!d\.done \|\| d\.done\.stopped\) restLabel\(\);/);
  assert.match(src, /saved === ok && !notSaved \? t\("solve\.all_saved"\)/);
});

test("R2-07 / R2-15 (bug hunt 2): a load that hands back the folder's last run redraws its rows, Done line and culling", () => {
  const fn = between("function applyLastRun(lr)", "\n}") ;
  assert.match(fn, /for \(const ev of lr\.rows \|\| \[\]\) rowDone\(ev\);/);
  assert.match(fn, /solveEnded\(\{done: lr\.done\}\);/);
  assert.match(html, /if \(LOCAL\) \{ drawRows\(\); drawSkipInfo\(\); drawTime\(\); restLabel\(\); applyLastRun\(d\.last_run\); \}/);
});

test("R2-02 (bug hunt 2, owner default 2026-12-05): the page names its tab (window.name, kept over F5), beats while open and shows a tab refusal", () => {
  assert.match(html, /const TAB = NONCE \? "" : \(\/\^astro-id-tab-\/\.test\(window\.name\) \? window\.name : \(window\.name = "astro-id-tab-" \+ Math\.random\(\)\.toString\(36\)\.slice\(2\)\)\);/);
  assert.match(html, /const API = B\.makeApi\(\(u, o\) => fetch\(u, o\), NONCE, TAB\);/);
  assert.match(html, /const tabPoller = B\.makePoller\(async \(\) => \{ await api\("api\/local\/tab", \{\}\)\.catch\(\(\) => \{\}\); return !serverStale; \}, 15000\);/);
  assert.match(html, /if \(LOCAL\) tabPoller\.start\(\);/);
  assert.match(between("async function api(path, body)", "\n}"), /if \(e\.tab && LOCAL\) \{ \$\("loadinfo"\)\.innerHTML = `<span class="warn">\$\{esc\(tx\(e\.message\)\)\}<\/span>`; e\.message = t\("tab\.not_here"\); \}/);
});

test("R2-14 (bug hunt 2): the For-folder choice counts '1 photo', not '(1 photos)'", () => {
  assert.match(html, /o\.textContent = t\("step1\.scope_folder", \{name: f\.split\("\/"\)\.pop\(\) \|\| f, n: k\}\);/);
  assert.equal(t("step1.scope_folder", {name: "astro", n: 1}), "folder astro (1 photo)");
  assert.equal(t("step1.scope_folder", {name: "astro", n: 2}), "folder astro (2 photos)");
});

test("R2-05 (bug hunt 2, behaviour): restLabel offers the rest only when some photos are saved and some are not", () => {
  const src = between("let restOnly = false;", "function startRows(paths)");
  const el = {solve: {textContent: "Plate solve again", className: "secondary"}};
  const mk = new Function("$", "plural", "photos", "rowState",
    "let restOnly = false;" + src.replace("let restOnly = false;", "") + "\nreturn {restLabel, savedPath, get rest() { return restOnly; }};");
  const photos = [{path: "a", _on: true, sky: {}}, {path: "b", _on: true}, {path: "c", _on: true}];
  const rowState = new Map([["b", {state: "done", saved: false, row: {status: "failed"}}]]);
  const f = mk((id) => el[id], plural, photos, rowState);
  assert.equal(f.savedPath("a"), true); assert.equal(f.savedPath("b"), false); assert.equal(f.savedPath("c"), false);
  f.restLabel();
  assert.equal(f.rest, true); assert.equal(el.solve.textContent, "Solve the 2 photos left");
  photos.forEach((p) => { p.sky = {}; }); rowState.clear(); el.solve.textContent = "Plate solve again";
  f.restLabel();
  assert.equal(f.rest, false); assert.equal(el.solve.textContent, "Plate solve again");
});

test("skip (owner 2026-12-06, 0.4.0): a daytime exposure is skipped, a choice on the row wins and is sent with the setup", () => {
  const src = between("const DAY_EXPOSURE = 1 / 30;", "function rowInfo(p)");
  const S = {draws: 0, saves: 0};
  const el = {skipinfo: {hidden: true, innerHTML: ""}, rowsBox: {hidden: true}};
  const mk = new Function("$", "esc", "plural", "base", "photos", "LOCAL", "drawRows", "autosave",
    src + "\nreturn {skipWhy, setSkip, loadSkips, drawSkipInfo, get names() { return {skip: [...skipNames], solve: [...solveNames]}; }};");
  const ph = [{path: "/n/day.jpg", filename: "day.jpg", exposure_s: 1 / 250}, {path: "/n/sky.jpg", filename: "sky.jpg", exposure_s: 15},
              {path: "/n/dawn.jpg", filename: "dawn.jpg", exposure_s: 1.3}, {path: "/n/noexif.jpg", filename: "noexif.jpg"}];
  const k = mk((id) => el[id], esc, plural, (x) => x.split("/").pop(), ph, true, () => S.draws++, () => S.saves++);
  k.loadSkips(null);
  assert.equal(k.skipWhy(ph[0]), "not a night-sky photo (1/250 s exposure)");
  assert.equal(k.skipWhy(ph[1]), null); assert.equal(k.skipWhy(ph[2]), null); assert.equal(k.skipWhy(ph[3]), null);
  k.drawSkipInfo();
  assert.equal(el.skipinfo.hidden, false); assert.match(el.skipinfo.innerHTML, /1 of 4 photos are skipped/); assert.equal(el.rowsBox.hidden, false);
  k.setSkip(ph[0], false); k.setSkip(ph[1], true);              // Solve it on the daytime one, Skip on a sky one
  assert.equal(k.skipWhy(ph[0]), null); assert.equal(k.skipWhy(ph[1]), "you marked it skip");
  assert.deepEqual(k.names, {skip: ["sky.jpg"], solve: ["day.jpg"]});
  assert.equal(S.saves, 2);
  k.setSkip(ph[0], true);                                       // back to the rule: no stored choice left
  assert.deepEqual(k.names, {skip: ["sky.jpg"], solve: []});
  k.loadSkips({skip: {skip: ["dawn.jpg"], solve: []}});
  assert.equal(k.skipWhy(ph[2]), "you marked it skip"); assert.equal(k.skipWhy(ph[1]), null);
});

test("machine check 2026-12-06 (0.4.0): one photo without GPS reads 'this photo', not 'these 1 photo'", () => {
  const p = loadPanel();
  p.page.loaded({photos: [row(false)], folders: {}});
  assert.equal(p.page.locBadge().text, "no GPS in this photo");
});

test("solve speed (0.12.0, owner 2026-12-15): step 3 has the three choices, full first; the setup sends and restores solve_mode", () => {
  const sel = html.slice(html.indexOf('<select id="solveMode">'), html.indexOf("</select>", html.indexOf('<select id="solveMode">')));
  assert.deepEqual([...sel.matchAll(/<option value="([a-z_]+)"/g)].map((m) => m[1]), ["full", "fast", "coarse_fine"]);
  assert.ok(html.indexOf('id="solveMode"') > html.indexOf('id="s3"') && html.indexOf('id="solveMode"') < html.indexOf('id="s4"'));
  assert.match(html, /solve_mode: modeValue\(\)/);
  assert.match(html, /setSolveMode\(f\.solve_mode\)/);
});

// 0.12.7 owner (2026-12-17) "call grading cull grade and/or remove? ... counts need to specify at what confidence.
// is it always 65?": no solve grade in the list, the results or the viewer meta; "Cull grade" only in Culling; the
// step 3 counts are names at the step 4 cut, said above the table and in each header's tooltip.
function rowsTable(cut, rowState, ph) {
  const src = between("function rowInfo(p) {", '$("rows").addEventListener');
  const el = {}, heads = ["stars", "constellations", "planets", "deep_sky", "names"].map((k) => ({dataset: {sort: k}, title: ""}));
  const $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", innerHTML: "", value: "", tBodies: [{innerHTML: "", querySelectorAll: () => []}]});
  const doc = {querySelectorAll: (sel) => sel === "#rows th[data-cut-tip]" ? heads : []};
  const mk = new Function("$", "esc", "photos", "LOCAL", "rowState", "solvingNow", "skipWhy", "viewerOn", "vPath", "shotHm", "base",
    "shutter", "queueThumb", "drawSolveBadge", "saveCut", "document",
    src + "\nreturn {rowInfo, drawRows, byKindAt, drawCutHeads};");
  const k = mk($, esc, ph, true, rowState, null, () => null, () => false, () => null, () => "21:00", (x) => x.split("/").pop(),
    String, () => {}, () => {}, () => cut, doc);
  return {k, el, heads};
}
const SKY = {found: 6, cut: 65, by_kind: {stars: 2, constellations: 1, planets: 0, deep_sky: 1},
             scores: {stars: [90, 70, 40], constellations: [66], planets: [], deep_sky: [85]}};

test("grade labels (0.12.7): the step 3 list has no Grade column and no grade cell; Culling says Cull grade", () => {
  const rows = html.slice(html.indexOf('<table id="rows">'), html.indexOf("</table>", html.indexOf('<table id="rows">')));
  const res = html.slice(html.indexOf('<table id="results">'), html.indexOf("</table>", html.indexOf('<table id="results">')));
  const cull = html.slice(html.indexOf('<table id="cull">'), html.indexOf("</table>", html.indexOf('<table id="cull">')));
  for (const t of [rows, res]) { assert.doesNotMatch(t, /grade/i); }
  assert.match(cull, /data-i18n="col\.cull_grade">Cull grade<\/th>/);
  assert.doesNotMatch(html, /col\.grade|viewer\.grade|data-sort="grade"/);
  const ph = [{path: "/n/06.jpg", filename: "06.jpg"}];
  const {k, el} = rowsTable(65, new Map([["/n/06.jpg", {state: "done", saved: true, row: {status: "solved", grade: "C", sky: SKY}}]]), ph);
  k.drawRows();
  const tr = el.rows.tBodies[0].innerHTML;
  assert.doesNotMatch(tr, />C</, "the solve grade is not drawn");
  assert.equal(k.rowInfo(ph[0]).grade, undefined);
});

test("grade labels (0.12.7): the viewer meta has no grade; Solver notes call it Solve check; the tooltip legend drops it", () => {
  const meta = between("// 0.12.7 owner \"call grading cull grade", "drawCalibration(d.calibration, d.debug);");
  assert.doesNotMatch(meta, /calibration\.grade|d\.grade|viewer\.grade/);
  assert.match(meta, /\.replace\(\/ grade \[A-Z\]\\b\/, ""\)/);
  assert.match(html, /\[t\("debug\.solve_check"\), c\.grade \?/);
  assert.equal(en["debug.solve_check"], "Solve check");
  assert.match(html, /t\("log\.objects", \{objects: ev\.objects\}\)/);
  assert.doesNotMatch(en["export.legend"], /grade/);
});

test("count cut (0.12.7): the counts are names at the step 4 cut; 80 recounts every row and the header says 80", () => {
  const ph = [{path: "/n/02.jpg", filename: "02.jpg", sky: SKY}];
  const at65 = rowsTable(65, new Map(), ph);
  assert.deepEqual(at65.k.byKindAt(SKY), {stars: 2, constellations: 1, planets: 0, deep_sky: 1});
  at65.k.drawRows();
  assert.equal(at65.el.rowsCut.textContent, "Counts are names at confidence ≥ 65, saved with this folder:");
  assert.equal(at65.heads[0].title, "named stars at confidence 65 or more");
  assert.equal(at65.heads[4].title, "names at confidence 65 or more");
  const at80 = rowsTable(80, new Map(), ph);
  assert.deepEqual(at80.k.byKindAt(SKY), {stars: 1, constellations: 0, planets: 0, deep_sky: 1});
  at80.k.drawRows();
  assert.equal(at80.el.rowsCut.textContent, "Counts are names at confidence ≥ 80, saved with this folder:");
  assert.equal(at80.heads[2].title, "Sun, Moon and planets at confidence 80 or more");
  assert.match(at80.el.rows.tBodies[0].innerHTML, /<td class="n narrow"><button class="link" data-view="0">2<\/button><\/td>/, "Names = 1 + 0 + 0 + 1");
  // an older server without scores: its by_kind stands
  assert.deepEqual(at80.k.byKindAt({by_kind: {stars: 5}}), {stars: 5});
  // the step 4 slider recounts the rows; a loaded cut does too
  assert.match(html, /\$\("saveScore"\)\.oninput = \(\) => \{[^}]*drawRows\(\); \};/);
  assert.match(html, /\$\("saveScore"\)\.value = cut; showSaveCut\(\); if \(LOCAL\) drawRows\(\);/);
  assert.doesNotMatch(html, /confidence 65\+/);
});

test("counts slider (0.12.9): standalone shows a slider beside the counts note; it moves the saved cut", () => {
  assert.match(html, /<span id="rowsCut"><\/span> <input type="range" id="rowsCutRange" min="0" max="100" step="5"/);
  assert.match(html, /\$\("rowsCutRange"\)\.hidden = !LOCAL;/);
  assert.match(html, /\$\("rowsCutRange"\)\.oninput = \(\) => \{ \$\("saveScore"\)\.value = \$\("rowsCutRange"\)\.value; \$\("saveScore"\)\.oninput\(\); \};/);
  assert.match(html, /\$\("rowsCutRange"\)\.addEventListener\("change", autosave\);/);
  assert.equal(en["rows.cut_aria"], "Count names at confidence at or above");
});

test("viewer tabs (0.12.17): Export tab ticks save through step 6's ticks; the Change / More links open steps 1, 2 and 6", () => {
  // owner 2026-12-18 "... export label ... as tabs": the export options in the tab reuse step 6's state, saved with the folder
  assert.match(html, /for \(const id of \["exLines", "exScores", "exLegend"\]\) \$\(id\)\.addEventListener\("change", autosave\);/);
  const tick = between("function vExportTick(e) {", "$(\"vp-export\").addEventListener");
  assert.match(tick, /\$\(ex\)\.checked = e\.target\.checked;\s*\$\(ex\)\.dispatchEvent\(new Event\("change"\)\);/);
  assert.match(html, /\$\("vLocGo"\)\.onclick = \(\) => openStep\(1\);\s*\$\("vTimeGo"\)\.onclick = \(\) => openStep\(2\);\s*\$\("vExGo"\)\.onclick = \(\) => openStep\(6\);/);
  const open = between("function openStep(n) {", "$(\"vLocGo\")");
  assert.match(open, /openOnly\(n\)/);
  // one photo through the normal export, the step 6 view and options
  const one = between("async function exportOne() {", "$(\"vExBtn\").onclick");
  assert.match(one, /api\("api\/export", \{paths: \[path\], view: savedView\(\), options: exportOpts\(\)\}\)/);
  // the step 6 step number the link names is the export step
  assert.match(html, /<summary>5\. <span data-i18n="step6\.title">Export labeled copies<\/span>/);
  assert.equal(en["vex.more"], "More in step {n}");
});

test("Export tab link (0.12.19): names the number the Export step shows (4 in standalone, 6 in the Facet panel)", () => {
  // coordinator 2026-12-18: the link read "More in step 6" while standalone titles the step "4. Export labeled copies"
  assert.match(html, /\$\("vExGo"\)\.textContent = t\("vex\.more", \{n: stepNo\("s6"\)\}\)/);
  assert.doesNotMatch(html, /id="vExGo" data-i18n=/);   // a language switch must not put the fixed text back
  assert.match(html, /replace\(\/\^\\d\\\.\/, "3\."\)/);   // localWords renumbers Export to 3. (0.13.0)
  const src = between("function stepNo(id) {", "function drawVExport() {");
  const stepNo = new Function("$", "return " + src.trim().replace(/^function stepNo\(id\) \{/, "function (id) {"))(
    (id) => ({querySelector: () => ({textContent: id === "s6" ? "3. Export labeled copies " : "5. Export"})}));
  assert.equal(stepNo("s6"), "3");
  assert.equal(new Function("$", "return " + src.trim().replace(/^function stepNo\(id\) \{/, "function (id) {"))(() => ({}))("s6"), "5",
    "no summary (the test harness, the Facet panel's default): 5");
});

test("viewing (0.12.18): the closed setup steps hide while the viewer is open; a step a tab link opens still shows", () => {
  assert.match(html, /body\.viewing details\.step:not\(#sv\):not\(\[open\]\) \{ display:none; \}/);
  assert.match(html, /\$\("sv"\)\.hidden = false; \$\("sv"\)\.open = true; openOnly\(0\);\s*document\.body\.classList\.add\("viewing"\);/);
  assert.match(html, /\$\("sv"\)\.hidden = true; vIdx = -1; \+\+vSeq;\s*document\.body\.classList\.remove\("viewing"\);/);
});

test("step 1 badge (0.12.19): photos with their own GPS use it; the badge says so and asks a site for the rest", () => {
  const p = loadPanel();
  p.page.loaded({photos: [row(true, {gps_source: "photo", photo_gps: [47.6, 6.9]}), row(false), row(false)], folders: {}});
  assert.equal(p.page.locBadge().text, "1 of 3 photos use their own GPS; set a site below for the rest");
  assert.equal(p.page.locBadge().warn, false);   // 0.13.0: optional, never amber
  p.page.set([row(true, {gps_source: "photo", photo_gps: [47.6, 6.9]}), row(true, {gps_source: "folder-config"})],
    {a: {site: {name: "Tierra", lat: 1, lon: 2}, file: "x"}});
  assert.equal(p.page.locBadge().text, "Tierra · 1 of 2 photos use it (1 has its own GPS)", "B-P36");
  assert.match(html, /const GPS_WORDS = \{"photo": "gps\.photo",/);
  assert.equal(en["gps.photo"], "photo GPS");
});

test("step 2 badge (0.12.19, gui-tester D2): a fit made in this PC's guessed zone is no suggestion", () => {
  const t = timePanel(true);
  t.el.offset = {value: ""}; t.el.tol = {value: "15"};
  t.page.tf = {frames: 1, offset: "-9h41m", zone_guess: true};
  t.page.drawTime();
  assert.equal(t.el.st2.textContent, "camera clock right ±15 min · JPG");
  t.page.tf = {frames: 1, offset: "+28m"};
  t.page.drawTime();
  assert.match(t.el.st2.textContent, / · Auto has a suggestion$/);
});

test("0.13.3 (gui-tester recheck of 0.13.2): Clear in the Time or Location tab says Cleared, not \"Saved in\" a removed file", async () => {
  const src = between("let pSavedFor = null;", "function photoTimeBody()");
  const el = {};
  const $ = (id) => (el[id] = el[id] || {innerHTML: "", textContent: "", querySelector: () => ({})});
  const answers = [];
  const mk = new Function("$", "esc", "api", "vPath", "photos", "showViewerPhoto", "resolveOne", "vIdx", "resolveWord", "RESOLVE_WORDS",
    src + "\nreturn {savePhotoInfo};");
  const k = mk($, esc, async () => answers.shift(), () => "D:/n/a.jpg", [{path: "D:/n/a.jpg"}], () => {}, () => {}, 0,
    () => "again", {again: ["viewer.resolve", "viewer.resolve_tip"]});
  answers.push({file: "D:/n/a.jpg.astro-id.toml", info: {time: "2026-01-01T22:00:00"}});
  await k.savePhotoInfo({time: "2026-01-01T22:00:00"});
  assert.match(el.pSaved.innerHTML, /Saved in a\.jpg\.astro-id\.toml\. Solve again to use it/);
  for (const clear of [["time", "clock_offset", "timezone"], ["site"]]) {
    answers.push({file: null, info: {}});
    await k.savePhotoInfo({clear});
    assert.match(el.pSaved.innerHTML, /Cleared: this photo uses the folder&#39;s settings again\. Solve again to use it\./);
    assert.doesNotMatch(el.pSaved.innerHTML, /Saved in/);
  }
});


test("B-P23 (0.15.1): Folder info has a share_site checkbox, off by default, with a privacy tooltip, saved by opts()", () => {
  const box = between('<h3 class="fhead" data-i18n="finfo.site">', '<div id="s2" class="fsub">');
  assert.match(box, /<input type="checkbox" id="shareSite">/);
  assert.ok(!/id="shareSite"[^>]*checked/.test(box), "default off");
  assert.match(box, /data-i18n-title="finfo\.share_site_tip"/);
  assert.match(en["finfo.share_site_tip"], /stay on this computer/);
  assert.ok(!en["finfo.share_site_tip"].includes("\n"));
  assert.match(html, /share_site: \$\("shareSite"\)\.checked/);
  assert.match(html, /\$\("shareSite"\)\.checked = fcfg\.share_site === true;/);
  assert.match(html, /\$\("shareSite"\)\.addEventListener\("change", \(\) => autosave\(\)\)/);
});

test("B-P21 (0.15.1): the Camera clock zone box shows the saved zone or nothing, and its emptied value is sent", () => {
  assert.match(html, /\$\("tz"\)\.value = f\.timezone \|\| \(fcfg && fcfg\.timezone\) \|\| "";/);
  assert.match(html, /tz: \$\("tz"\)\.value\.trim\(\)/);
  assert.match(html, /for \(const id of \["offset", "tol", "tz"\]\) \$\(id\)\.addEventListener\("change"/);
});

// B-P22 (0.15.1) and #28 (0.17.1 GUI run): the Site name Preview suggests
function siteNamer(folders, state, extra) {
  const src = between("let pickedName = null;", "function swapHint(");
  return new Function("folders", "state", "loadedAlbum", "setupCtx",
    src + "\nreturn {scopeSite, pageNames, previewSiteName, pick(n) { pickedName = n; }};")(folders, state, null, null, extra);
}
test("B-P22 (0.15.1, GUI run): previewing a new spot over a saved site does not keep the saved site's name", () => {
  const folders = {"D:/b": {site: {name: "Field B", lat: 10, lon: 20}}};
  const k = siteNamer(folders, {});
  const name = (cur, lat, lon) => k.previewSiteName(cur, k.scopeSite({folder: "D:/b"}), k.pageNames("b"), "b", lat, lon);
  assert.equal(name("Field B", 11, 21), "b", "a new spot: the folder's name, not the saved site's");
  assert.equal(name("", 10, 20), "Field B", "its own spot: its own saved name");
  assert.equal(name("My hill", 11, 21), "My hill", "a typed name stays");
});
test("#28: a site at the same spot saved for another folder never lends its name; a picked name stays", () => {
  // folder A has a saved site at the spot typed for folder B: Preview for B suggests B's own name
  const folders = {"D:/a": {site: {name: "Field A", lat: 10, lon: 20}}, "D:/b": {}};
  const k = siteNamer(folders, {last_site: {name: "Field A", lat: 10, lon: 20}});
  const own = k.scopeSite({folder: "D:/b"});
  assert.equal(own, null, "folder B has no site of its own (the set's first site is folder A's)");
  assert.equal(k.previewSiteName("", own, k.pageNames("b"), "b", 10, 20), "b", "before: Field A");
  assert.equal(k.previewSiteName("Field A", own, k.pageNames("b"), "b", 10, 20), "b", "a name the page filled before follows too");
  assert.equal(k.previewSiteName("Ridge", own, k.pageNames("b"), "b", 10, 20), "Ridge", "the name typed stays");
  // a saved site picked by its name (pill or Last site): its name stays even when it is another folder's
  k.pick("Field A");
  assert.equal(k.previewSiteName("Field A", own, k.pageNames("b"), "b", 10, 20), "Field A");
  // the page wiring: Preview asks previewSiteName for the scope's own site; the pills and Last site mark the pick;
  // typing a spot drops it
  const check = between('$("locCheck").onclick = async () => {', "let pickedName = null;");
  assert.match(check, /\$\("locName"\)\.value = previewSiteName\(\$\("locName"\)\.value, scopeSite\(scope\), pageNames\(r\.scope\.name\), r\.scope\.name, r\.lat, r\.lon\);/);
  assert.doesNotMatch(check, /state\.last_site && state\.last_site\.name\) \|\|/);
  assert.match(html, /\$\("locName"\)\.value = pickedName = s\.name; \$\("locCheck"\)\.onclick\(\);/);
  assert.match(html, /if \(s\.name\) \$\("locName"\)\.value = pickedName = s\.name;/);
});

test("B-P34 (0.15.1): the Site name box shows the start of a long name after Preview", () => {
  const src = between('$("locCheck").onclick = async () => {', "function swapHint(");
  assert.match(src, /\$\("locName"\)\.focus\(\); if \(\$\("locName"\)\.setSelectionRange\) \{ \$\("locName"\)\.setSelectionRange\(0, 0\); \$\("locName"\)\.scrollLeft = 0; \}/);
});

// ---- panel polish 0.15.2 (plan 2026-12-22-panel-polish) ---
test("B-P29: a tab refusal is said once: in full under Loaded, the load's own line stays empty, other lines say 'not done here'", async () => {
  const tabErr = () => Object.assign(new Error("astro-id is open in another browser tab, and only one tab can use it at a time."), {tab: true});
  const p = localPanel((path_) => path_ === "api/pick/use" ? tabErr() : {recent: [], albums: []}, S);
  p.el.typedPath.value = "D:/y";
  await p.el.typedGo.onclick(); await tick();
  assert.equal(p.el.typedMsg.innerHTML, "", "the load's line does not repeat it");
  // the page's api(): the full text goes under Loaded once, the caller gets the short line
  const src = between("async function api(path, body)", "\n}") + "\n}";
  const el = {};
  const $ = (id) => (el[id] = el[id] || {innerHTML: ""});
  const call = new Function("$", "API", "esc", "tx", "t", "LOCAL", "updating", "markDown", "markStale", "checkVersion", "B", "serverDown", "clearDown",
    src + "\nreturn api;")($, {call: async () => { throw tabErr(); }}, esc, (s) => s, (k) => en[k], true, null, () => {}, () => {}, () => {}, B, false, () => {});
  await assert.rejects(call("api/location", {}), (e) => e.tab && e.message === "Not done here: astro-id is in use in another tab (see the top of the page).");
  assert.match(el.loadinfo.innerHTML, /^<span class="warn">astro-id is open in another browser tab/);
  // the reload paths never overwrite that line with the short one
  assert.match(html, /\} catch \(e\) \{ loadedKey = ""; if \(!e\.tab\) \$\("loadinfo"\)\.innerHTML/);
  assert.match(html, /\} catch \(e\) \{ if \(!e\.tab\) \$\("loadinfo"\)\.innerHTML = `<span class="err">\$\{esc\(tx\(e\.message\)\)\}<\/span>`; if \(typeof resumeThumbs === "function"\) resumeThumbs\(\); \}\r?\n  loadingNow = false;/);
  assert.match(html, /\} catch \(e\) \{ msg\.innerHTML = e\.tab \? "" : errHtml\(e\); if \(typeof resumeThumbs/, "the File Explorer pick too");
});

test("B-P25: the Folder info line names where the next save goes, and the older file read until then", () => {
  const src = between("// B-P25: the line names where the next save goes", "$(\"folderNotes\").addEventListener");
  const el = {};
  const $ = (id) => (el[id] = el[id] || {textContent: ""});
  const draw = new Function("$", "t", src + "\nreturn drawInfoFile;")($, (k, v) => en[k].replace(/\{(\w+)\}/g, (_, n) => v[n]));
  draw({file: "D:/n/astro-id.json", target: "D:/n/astro-id.toml", read_from: "D:/n/astro-id.json"});
  assert.equal(el.infoFile.textContent, "Saved as you change it, in D:/n/astro-id.toml. Nothing is inherited from other folders. Until then the older astro-id.json is read.");
  draw({file: "D:/n/astro-id.toml", target: "D:/n/astro-id.toml", read_from: null});
  assert.equal(el.infoFile.textContent, "Saved as you change it, in D:/n/astro-id.toml. Nothing is inherited from other folders.");
  draw({file: "D:\\n\\astro-id.toml"});   // an older server without target
  assert.match(el.infoFile.textContent, /in D:\/n\/astro-id\.toml\./);
  draw({});
  assert.equal(el.infoFile.textContent, en["finfo.not_saved"]);
  // a save that moved the older file on: the folder reads the target now, so a later redraw names no old file
  const folders = {"D:/n": {file: "D:/n/astro-id.json", target: "D:/n/astro-id.toml", read_from: "D:/n/astro-id.json"}};
  const k = new Function("$", "t", "folders", src + "\nreturn {savedTo, drawInfoFile};")($, (key, v) => en[key].replace(/\{(\w+)\}/g, (_, n) => v[n]), folders);
  k.savedTo(["D:/n/a.jpg.astro-id.toml"], true);
  assert.equal(folders["D:/n"].read_from, "D:/n/astro-id.json", "a photo's own file changes nothing of the folder");
  k.savedTo(["D:/n/astro-id.toml"]);
  assert.deepEqual([folders["D:/n"].file, folders["D:/n"].read_from], ["D:/n/astro-id.toml", null]);
  k.drawInfoFile(folders["D:/n"]);
  assert.doesNotMatch(el.infoFile.textContent, /astro-id\.json/);
  assert.match(html, /const r = await saveSetup\(\); if \(r && Array\.isArray\(r\.written\) && r\.written\[0\]\) savedTo\(r\.written\);/);
});

test("B-P26 / B-P27: the notes box takes the row; step 1's title never breaks and says '(optional)' on a phone, its status no 'optional'", () => {
  assert.match(html, /label\.notesline \{ display:flex; flex:1 1 100%;/);
  assert.match(html, /<div class="row"><label class="notesline"><span data-i18n="finfo\.notes">Notes<\/span> <input type="text" class="grow" id="folderNotes"/);
  assert.match(html, /details\.step > summary > span:not\(\.st\) \{ white-space:nowrap; \}/);
  assert.equal(en["step1.optional_short"], "(optional)");
  for (const k of ["loc.no_gps", "loc.needed"]) assert.doesNotMatch(JSON.stringify(en[k]), /optional/i, k);
});

test("B-P36 (0.15.2): with a site, the badge says how many use it and how many keep their own GPS, never 'all'", () => {
  const p = loadPanel();
  const own = () => row(true, {gps_source: "photo", photo_gps: [47.6, 6.9]}), site = () => row(true, {gps_source: "folder-config"});
  const f = {a: {site: {name: "Tierra", lat: 1, lon: 2}, file: "x"}};
  p.page.set([own(), ...Array.from({length: 8}, site)], f);
  assert.equal(p.page.locBadge().text, "Tierra · 8 of 9 photos use it (1 has its own GPS)");
  p.page.set([own(), own(), site()], f);
  assert.equal(p.page.locBadge().text, "Tierra · 1 of 3 photos use it (2 have their own GPS)");
  p.page.set([site(), site()], f);
  assert.equal(p.page.locBadge().text, "Tierra · all 2 photos", "no own GPS: all of them");
  // #22: every photo keeps its own GPS: the site is not used, said in words, never "0 of N photos use it"
  p.page.set([own(), own(), own()], f);
  assert.equal(p.page.locBadge().text, "all 3 photos have their own GPS; the site is not used");
  assert.doesNotMatch(p.page.locBadge().text, /\b0 of\b/);
  p.page.set([own()], f);
  assert.equal(p.page.locBadge().text, "the photo has its own GPS; the site is not used");
  p.page.set([site(), site()], {a: {site: {lat: 1, lon: 2}, file: "x"}});
  assert.equal(p.page.locBadge().text, "saved site · all 2 photos");
});

test("B-P35 (0.15.2): on a phone a long step status wraps to a second line instead of being cut", () => {
  assert.match(html, /@media \(max-width: 560px\) \{ details\.step > summary \{ flex-wrap:wrap; \} details\.step > summary \.st \{ white-space:normal; max-width:100%; flex:1 1 14em; \} \}/);
  // the wide rule (one line, cut with an ellipsis) stays for wider windows
  assert.match(html, /details\.step > summary \.st \{ font-weight:400;[^}]*white-space:nowrap; max-width:60%; \}/);
});

test("#21: Remove site drops the scope folder's saved site (standalone only), reloads, says Solve again", async () => {
  const src = between("/* #21 Remove site", "/* #21 end */");
  const el = {};
  const $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", innerHTML: "", value: "", disabled: false, title: ""});
  const calls = [], said = [];
  const make = (LOCAL, folders, scope) => new Function("$", "esc", "t", "tx", "LOCAL", "folders", "locScope", "api", "holdSolve", "reloadLoc", "drawPreviewBtn", "openSteps",
    src + "\nreturn {drawRemoveSite, removeSite};")($, esc, (k, v) => k + (v ? JSON.stringify(v) : ""), (m) => m, LOCAL, folders, () => scope,
    async (p, b) => { calls.push([p, b]); return {removed: true, written: ["D:/x/astro-id.toml"], scope: {kind: "folder", folder: "D:/x"}}; },
    (on) => said.push(["hold", on]), async () => { said.push(["reload"]); $("s1").open = false; }, () => {},
    (was) => { if (was) said.push(["reopen", was]); return ["s1"]; });
  const withSite = {"D:/x": {site: {name: "Tierra", lat: 1, lon: 2}}};
  let k = make(true, withSite, {folder: "D:/x"});
  k.drawRemoveSite();
  assert.equal(el.locRemove.hidden, false, "a folder with a saved site: offered");
  make(true, {"D:/x": {}}, {folder: "D:/x"}).drawRemoveSite();
  assert.equal(el.locRemove.hidden, true, "no saved site: nothing to remove");
  make(true, withSite, {album_id: 3}).drawRemoveSite();
  assert.equal(el.locRemove.hidden, true, "an album scope: removed per folder only");
  make(false, withSite, {folder: "D:/x"}).drawRemoveSite();
  assert.equal(el.locRemove.hidden, true, "Facet mode: the site is the photos' GPS in Facet; not offered");
  $("locText").value = "1, 2"; $("locName").value = "Tierra"; $("solve").disabled = false; $("s1").open = true;
  k = make(true, withSite, {folder: "D:/x"});
  await k.removeSite();
  assert.deepEqual(calls[0], ["api/location", {scope: {folder: "D:/x"}, remove: true}]);
  // GUI run: the reload folded step 1 over the message; the steps open before stay open
  assert.deepEqual(said, [["hold", true], ["reload"], ["reopen", ["s1"]], ["hold", false]]);
  assert.equal(el.locText.value, "", "the box no longer shows the removed site");
  assert.match(el.locMsg.innerHTML, /step1\.site_removed/);
  assert.equal(en["step1.site_removed"], "Site removed from this folder. Solve again to use it.");
  assert.equal(en["step1.remove_folder_site"], "Remove site");
  assert.match(html, /<button class="secondary" id="locRemove" hidden title="[^"]+" data-i18n-title="step1\.remove_folder_site_tip" data-i18n="step1\.remove_folder_site">Remove site<\/button>/);
});

// ---- fix-ui-cosmetic: #18 (R2-11, R2-12, R2-13, R2-17), #19 (R2-14 rest), #24 (layout at 390 and after a solve)
test("#19 (R2-14 rest): a photo with no camera time that did not solve has no stray dot in the viewer header", () => {
  const line = /\$\("vMeta"\)\.textContent = (\[shotHm\(p\), st && [^\n]*?\.join\(" · "\));/.exec(html);
  assert.ok(line, "the header is built as a list joined by dots");
  const run = (hm, failed) => new Function("shotHm", "p", "st", "t", `return ${line[1]};`)(
    () => hm, {}, {state: "done", row: {status: failed ? "failed" : "solved"}}, (k) => en[k]);
  assert.equal(run("", true), "not solved", "no time: no leading ' · '");
  assert.equal(run("21:04", true), "21:04 · not solved");
  assert.equal(run("21:04", false), "21:04");
  assert.equal(run("", false), "");
});

test("#19 (R2-14 rest): a folder of RAW files only says RAW in the Time badge and greys the JPG / RAW choice", () => {
  // the page's RAW list is the engine's (astro_id/imageio.py RAW_EXT)
  const py = fs.readFileSync(path.join(__dirname, "..", "..", "astro_id", "imageio.py"), "utf8");
  const exts = /RAW_EXT = \{([^}]*)\}/.exec(py)[1].match(/"\.([a-z0-9]+)"/g).map((x) => x.slice(2, -1));
  for (const e of exts) assert.equal(B.isRawFile(`D:/n/a.${e.toUpperCase()}`), true, e);
  for (const e of ["jpg", "jpeg", "tif", "png", "xmp", "arw.json"]) assert.equal(B.isRawFile(`D:/n/a.${e}`), false, e);
  const src = between("function drawTime(f)", "/* Auto: only");
  const draw = (photos) => {
    const el = {}, $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", className: "", title: "", value: id === "tol" ? "15" : ""});
    new Function("$", "B", "photos", "let timeFit = null, timeSet = false, LOCAL = true, goodOffset = null; const srcValue = () => \"jpg\", flushSetup = () => {};\n"
      + src + "\ndrawTime();")($, B, photos);
    return el.st2.textContent;
  };
  assert.equal(draw([{path: "D:/n/a.ARW"}, {path: "D:/n/b.nef"}]), "camera clock right ±15 min · RAW");
  assert.equal(draw([{path: "D:/n/a.ARW"}, {path: "D:/n/b.JPG"}]), "camera clock right ±15 min · JPG", "a JPG among them: the choice counts");
  const p = loadPanel();
  p.page.loaded({photos: [{path: "D:/n/a.ARW", gps: [null, null]}, {path: "D:/n/b.cr3", gps: [null, null]}], folders: {}});
  assert.equal(p.el.rawinfo.textContent, "only RAW files here: they are solved from RAW");
  p.page.loaded({photos: [{path: "D:/n/a.JPG", gps: [null, null]}], folders: {}});
  assert.equal(p.el.rawinfo.textContent, "");
  p.page.loaded({photos: [{path: "D:/n/a.ARW", gps: [null, null]}], folders: {}});
  p.page.loaded({photos: [], folders: {}});
  assert.equal(p.el.rawinfo.textContent, "", "an empty folder after a RAW-only one: no stale note");
  assert.match(html, /for \(const v of \["jpg", "raw"\]\) \{ const r = document\.querySelector\(`input\[name="src"\]\[value="\$\{v\}"\]`\); if \(r\) r\.disabled = rawOnly; \}\r?\n  if \(!photos\.length\) \{/);
});

test("#24: no empty band in Plate solve after a solve; long site names, zones and the place hint fit their boxes", () => {
  const ended = between("function solveEnded(d) {", "\n}");
  assert.match(ended, /\$\("progBox"\)\.hidden = true;/, "the progress bar goes when the run ends");
  assert.doesNotMatch(ended, /visibility = "hidden"/, "it no longer keeps its 40 px");
  assert.match(html, /label\.fill \{ flex:1 1 16em; min-width:0; max-width:34em; \} label\.fill > input \{ flex:1 1 6em; min-width:0; \}/);
  assert.match(html, /@media \(max-width: 560px\) \{ label\.fill \{ flex-basis:100%; max-width:none; margin-right:0; \} \}/);
  assert.match(html, /<label class="fill"><span data-i18n="step1\.site_name">Site name<\/span> <input type="text" id="locName"/);
  assert.match(html, /<label class="fill" title="The zone the camera clock was set to/);
  assert.match(html, /<input type="text" id="pZone" size="20"/);
  assert.ok(en["step1.loc_placeholder"].length <= 40, "the place hint fits the box beside Preview at 390 px");
  assert.ok(html.includes(`placeholder="${en["step1.loc_placeholder"]}"`), "the page's first paint has the same words");
});

test("#18 R2-12: astro-id down mid-solve: step 3 stops saying Solving and hides Stop; the first answer puts the run back", () => {
  const src = between("let solveWasDown = false;", "\nasync function poll()");
  const el = {}, $ = (id) => (el[id] = el[id] || {hidden: false, textContent: ""});
  let shown = 0;
  let rowsDrawn = 0;
  const k = new Function("$", "t", "showProgress", "drawRows", "let solvingNow = 'D:/x/a.jpg';\n" + src + "\nreturn {solveDown, get was() { return solveWasDown; }, get now() { return solvingNow; }};")($, (x) => en[x], () => { shown++; }, () => { rowsDrawn++; });
  el.solveinfo = {textContent: "astro-id is not answering"};
  k.solveDown(true);
  assert.equal(el.stopBtn.hidden, true);
  assert.equal(el.st3.textContent, "astro-id not answering");
  assert.doesNotMatch(el.solveNow.textContent, /^Solving/);
  assert.equal(el.solve.textContent, "Waiting...", "the button does not say Solving either");
  assert.equal(k.was, true);
  // #30: no row keeps its spinner while it is down (showProgress sets the row again on the first answer)
  assert.equal(k.now, null); assert.equal(rowsDrawn, 1);
  k.solveDown(false);
  assert.equal(el.stopBtn.hidden, false); assert.equal(el.solveinfo.textContent, ""); assert.equal(shown, 1); assert.equal(k.was, false);
  assert.equal(el.solve.textContent, "Solving...");
  assert.match(html, /body\.local #solveNow \{ word-break:normal; overflow-wrap:anywhere; \}/, "the sentence wraps at spaces on a phone");
  const poll = between("async function poll() {", "for (const ev of d.events)");
  assert.ok(poll.indexOf("if (solveWasDown) solveDown(false);") > poll.indexOf("if (sent !== after) return true;"), "an answer clears it");
  // Plate solve pressed while astro-id is down: nothing started, and nothing says "Trying again"
  assert.match(html, /const down = LOCAL && \(e\.transient \|\| e\.stale\);\r?\n\s*\$\("solveinfo"\)\.innerHTML = `<span class="err">\$\{esc\(down \? t\("solve\.not_started"\) : tx\(e\.message\)\)\}<\/span>`;/);
  assert.doesNotMatch(en["solve.not_started"], /trying again/i);
});

test("#18 R2-12: a thumbnail that failed while astro-id was down is asked for again when it answers", () => {
  const src = between("function retryThumbs() {", "\nfunction queueThumb");
  const img = (alt, src_) => ({alt, dataset: {thumb: "D:/x/" + alt + (src_ || "")}, getAttribute: () => src_ || null});
  const imgs = [img("-"), img("-", "blob:1"), img("")];
  const queued = [];
  new Function("document", "queueThumb", src + "\nretryThumbs();")({querySelectorAll: (sel) => { assert.equal(sel, 'img.th[data-thumb][alt="-"]'); return imgs.filter((i) => i.alt === "-"); }},
    (i, p) => queued.push(p));
  assert.deepEqual(queued, ["D:/x/-"], "only the failed one without a picture");
  assert.equal(imgs[0].alt, "");
  assert.match(between("function clearDown() {", "\n}"), /retryThumbs\(\);/);
});

test("#18 R2-13: the typed-path error is scrolled into view (a long Previous runs list put it under the screen edge)", () => {
  assert.match(between("async function localLoad(", "\n}"), /if \(msg\.innerHTML && msg\.scrollIntoView\) msg\.scrollIntoView\(\{block: "nearest"\}\);/);
  assert.match(between('$("typedGo").onclick', "\n};"), /\$\("typedMsg"\)\.scrollIntoView\(\{block: "nearest"\}\)/);
});

test("#18 R2-17: Undo on many photos counts as it goes, greys the rows, and keeps what was done when a batch fails", async () => {
  const src = between("const UNDO_BATCH = 4;", "async function undoConfirm()");
  const run = async (paths, failAt) => {
    const el = {saveinfo: {textContent: ""}}, said = [], sent = [];
    const $ = (id) => el[id];
    const api = async (p, b) => {
      said.push(el.saveinfo.textContent); sent.push(b.paths);
      if (failAt != null && sent.length === failAt) throw new Error("astro-id is not answering");
      return {photos: b.paths.length, object_tags: 2 * b.paths.length, status_tags: 0, sky_labels: b.paths.length, errors: 0, recorded: b.paths.length,
              not_removed: {yours: 0, failed: 0, total: 0}, why: {}, reports: b.paths.map((x) => ({path: x, changed: true, not_removed: []}))};
    };
    const k = new Function("LOCAL", "api", "$", "t", src + "\nreturn {undoRun, undoMerge};")(true, api, $, (key, v) => en[key].replace("{k}", v.k).replace("{n}", v.n));
    return {d: await k.undoRun(paths), said, sent};
  };
  const ps = Array.from({length: 10}, (_, i) => `D:/x/${i}.jpg`);
  const a = await run(ps);
  assert.deepEqual(a.sent.map((x) => x.length), [4, 4, 2]);
  assert.deepEqual(a.said, ["Removing what Astro saved: 0 of 10 photos done...", "Removing what Astro saved: 4 of 10 photos done...",
                            "Removing what Astro saved: 8 of 10 photos done..."]);
  assert.equal(a.d.photos, 10); assert.equal(a.d.object_tags, 20); assert.equal(a.d.sky_labels, 10); assert.equal(a.d.reports.length, 10);
  assert.equal(a.d.not_removed.total, 0);
  const b = await run(ps, 2);
  assert.equal(b.d.photos, 4); assert.deepEqual(b.d.asked, ps.slice(0, 4)); assert.equal(b.d.batch_error, "astro-id is not answering");
  const one = await run(ps.slice(0, 3));
  assert.deepEqual(one.sent.length, 1, "a few photos: one call, as before");
  assert.match(html, /body\.local\.undoing #rows tbody \{ opacity:\.45; \}/);
  assert.match(between("async function undoConfirm()", "\n}"), /if \(LOCAL\) document\.body\.classList\.add\("undoing"\);[\s\S]*finally \{ if \(LOCAL\) document\.body\.classList\.remove\("undoing"\);/);
});

// ---- fix-ui-27-30: #27 (two cuts), #30 (astro-id down: words; Culling box at 390 px). #28 sits with B-P22 above.
test("#27: the viewer header names its cut as a confidence, and step 3's cut when the two differ", () => {
  const m = /\$\("vMeta"\)\.textContent = (\[shotHm\(p\), t\("viewer\.names_at"[^\n]*?\.join\(" · "\));/.exec(html);
  assert.ok(m, "the header is built as a list joined by dots");
  const run = (shown, sc, cut) => new Function("shotHm", "p", "t", "L", "sc", "cut", `return ${m[1]};`)(() => "21:04", {}, t, {shown}, sc, cut);
  assert.equal(run(11, 52, 65), "21:04 · 11 names shown at confidence ≥ 52 · the photo list counts at ≥ 65", "before: '11 names at 52+'");
  assert.equal(run(1, 65, 65), "21:04 · 1 name shown at confidence ≥ 65", "one cut: said once");
  assert.match(html, /const sc = \(vView\(\)\.view\.score \?\? 65\), cut = saveCut\(\);/);
  assert.match(t("rows.cut_note", {n: 65}), /confidence ≥ 65/, "step 3 names its cut in the same words");
});

test("#30: astro-id down says the page recovers by itself; only a locked page (markStale) asks for a refresh", () => {
  const src = between("let serverDown = false", "/* Self-update.");
  const el = {}, $ = (id) => (el[id] = el[id] || {innerHTML: "", disabled: false});
  const cls = new Set(), stop = {stop() {}};
  const mk = () => new Function("$", "document", "esc", "tx", "B", "LOCAL", "solvePoller", "exPoller", "waitPoller", "failPoller", "retryThumbs", "MutationObserver",
    "let serverStale = false;\n" + src + "\nreturn {markDown, clearDown, markStale};")($,
    {body: {classList: {add: (c) => cls.add(c), remove: (c) => cls.delete(c)}}, getElementById: (id) => $(id)}, esc, (s) => s, B, true,
    stop, stop, stop, stop, () => {}, undefined);
  let k = mk();
  el.facet = {innerHTML: "Folder"};
  k.markDown();
  assert.equal(el.facet.innerHTML, `<b>${esc(B.STALE_LOCAL)}</b>`);
  assert.doesNotMatch(el.facet.innerHTML, /refresh/i, "before: 'then refresh this page'");
  k.clearDown();
  assert.equal(el.facet.innerHTML, "Folder", "the first answer takes it away");
  k = mk();
  k.markStale(B.UPDATE_LOST, "");
  assert.match(el.facet.innerHTML, /then refresh this page/, "the locked page still says how to get back");
  // the step 3 line while down is the same recovering words
  assert.match(html, /if \(LOCAL && e\.stale\) \{ \$\("solveinfo"\)\.textContent = tx\(B\.STALE_LOCAL\); solveDown\(true\); return true; \}/);
});

test("#30: at 390 px the Culling threshold box keeps its width (label above it under 561 px)", () => {
  const css = html.replace(/\r/g, "");
  assert.match(css, /#rule td:last-child label input \{ flex:0 0 auto; min-width:5em; \}/, "never squeezed by its label");
  assert.match(css, /@media \(max-width: 560px\) \{\n\s*#rule td:last-child label \{ display:block;[^}]*\}\n\s*#rule td:last-child label input \{ display:block;/);
  assert.match(html, /placeholder="\$\{esc\(t\("cull\.off"\)\)\}"/);
});

test("#28 (review): a picked site name is dropped on a scope change and on a new load", () => {
  assert.match(html, /\$\("locScope"\)\.onchange = \(\) => \{ pickedName = null;/);
  assert.match(html, /\$\("locName"\)\.value = ""; pickedName = null; \$\("locOverwrite"\)\.checked = false;/);
});

test("#28 (GUI run): step 1's Saved site button and box follow the scope picked, not the set's first site", () => {
  const src = between("let siteFilled = \"\";", "\n$(\"locScope\").onchange");
  const el = {}, $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", value: ""});
  const folders = {"D:/c": {site: {name: "Field A", lat: 35.2, lon: -116.1}}, "D:/d": {site: {name: "Ridge", lat: 35.2, lon: -116.1}}, "D:/e": {}};
  let scope = {folder: "D:/d"};
  const k = new Function("$", "t", "folders", "state", "locScope", "scopeSite", "siteText", "drawPreviewBtn", src + "\nreturn drawLastSite;")(
    $, t, folders, {}, () => scope, (sc) => sc && sc.folder != null ? (folders[sc.folder] || {}).site || null : null, (s) => `${s.lat}, ${s.lon}`, () => {});
  k();
  assert.equal(el.lastSite.textContent, "Saved site: Ridge 35.2000, -116.1000", "before: Field A");
  scope = {folder: "D:/e"}; k();
  assert.equal(el.lastSite.hidden, true, "a folder with no site of its own and no last site: no button");
  assert.equal(el.locText.value, "", "the box it filled for the other folder goes");
  el.locText.value = "1, 2"; scope = {folder: "D:/c"}; k();
  assert.equal(el.locText.value, "1, 2", "a typed spot stays");
  assert.match(html, /\$\("locScope"\)\.onchange = \(\) => \{ pickedName = null; drawLastSite\(\);/);
});

test("#28 (review 2): a click on Saved site fills the site it names (the scope's), not the set's first", () => {
  const src = between("let siteFilled = \"\";", "\n$(\"locScope\").onchange");
  const click = between('$("lastSite").onclick = () => {', "\n};");
  const el = {}, $ = (id) => (el[id] = el[id] || {hidden: false, textContent: "", value: ""});
  const folders = {"D:/a": {site: {name: "Field A", lat: 1, lon: 2}}, "D:/b": {site: {name: "Field B", lat: 3, lon: 4}}};
  let checked = 0;
  el.locCheck = {onclick: () => { checked++; }};
  new Function("$", "t", "folders", "state", "locScope", "scopeSite", "siteText", "drawPreviewBtn", "let pickedName = null;\n" + src + "\n" + click + "\n};")(
    $, t, folders, {}, () => ({folder: "D:/b"}), (sc) => (folders[sc.folder] || {}).site || null, (s) => `${s.lat}, ${s.lon}`, () => {});
  $("locText").value = ""; $("lastSite").onclick();
  assert.equal(el.locText.value, "3, 4", "before: Field A's 1, 2");
  assert.equal(el.locName.value, "Field B"); assert.equal(checked, 1);
});

// GitHub #35 (owner, 0.17.2): "I see Solve again but I don't see annotation when I open the photo": the viewer said
// Solve again on a photo never solved (no labels to draw), read as a solved photo whose labels went missing
function resolvePanel(info, tried) {
  const src = between("let resolving = null, resolveSaid = null;", "async function resolveOne()");
  const el = {};
  const $ = (id) => (el[id] = el[id] || {hidden: true, disabled: false, textContent: "", innerHTML: "", title: "", dataset: {}});
  $("solve");
  const photos = [{path: "D:/n/a.jpg"}];
  const k = new Function("$", "viewerOn", "rowInfo", "photos", "vIdx", src + "\nreturn {drawResolve, resolveWord, set(p) { vTried = p; }};")(
    $, () => true, () => info, photos, 0);
  if (tried) k.set("D:/n/a.jpg");
  k.drawResolve();
  return el;
}
test("#35: the viewer offers Solve this photo on a photo never solved, Solve again once it has a result", () => {
  let el = resolvePanel(null, false);
  assert.equal(el.vResolve.textContent, "Solve this photo");
  assert.equal(el.vCalResolve.textContent, "Solve this photo");
  assert.equal(el.vResolve.dataset.i18n, "viewer.solve_one", "a language change keeps the word");
  assert.equal(el.vResolve.title, en["viewer.solve_one_tip"]);
  assert.doesNotMatch(el.vResolve.title, /again/);
  for (const [info, tried] of [[{status: "solved", saved: true}, false], [{status: "failed"}, false], [null, true], [{wait: true}, true]]) {
    el = resolvePanel(info, tried);
    assert.equal(el.vResolve.textContent, "Solve again", JSON.stringify(info));
    assert.equal(el.vResolve.dataset.i18n, "viewer.resolve");
  }
  // the empty-photo note says it is not solved; the run's words follow the button
  assert.match(en["viewer.no_labels"], /^Not solved yet/);
  assert.equal(en["viewer.solving_one"], "Solving this photo…");
  assert.equal(en["viewer.solved_one"], "Solved and saved.");
  // drawLabels learns from the server whether the photo has a result (labels or solver notes) and redraws the button
  const dl = between("async function drawLabels(seq) {", "/* 0.7.0 owner");
  assert.match(dl, /vTried = d\.labels \|\| d\.calibration \? p\.path : null;/);
  assert.match(html, /const first = resolveWord\(photos\[vIdx\]\) === "first";/);
});

test("1.0.0 gui-tester: a label redraw while the photo loads does not leave the old photo under the new labels", async () => {
  const src = between("async function showViewerPhoto() {", "async function drawLabels(seq) {");
  const el = {};
  const $ = (id) => (el[id] = el[id] || {textContent: "", innerHTML: "", title: "", disabled: false, hidden: false,
    _src: "old.jpg", getAttribute(k) { return k === "src" ? this._src : null; },
    set src(u) { this._src = u; this._pending = u; }, get src() { return this._src; }});
  const drawn = [];
  const k = new Function("$", "photos", "vImage", "drawLabelsReal", "esc", "plain",
    "let vIdx = 1, vSeq = 0, vPhotoSeq = 0, vImgBusy = false, resolving = null, resolveSaid = null;\n" +
    "const viewerOn = () => true, zoomReset = () => {}, setHash = () => {}, base = (p) => p, t = (k) => k,\n" +
    "  shotHm = () => '', drawResolve = () => {}, drawPhotoInfo = () => {};\n" +
    "async function drawLabels(seq) { if (vImgBusy) return; drawLabelsReal(seq, vSeq, $('vImg').src); }\n" +
    src + "\nreturn {showViewerPhoto, drawLabels, redraw: () => drawLabels(++vSeq), get vSeq() { return vSeq; }};")(
    $, [{path: "D:/n/a.jpg"}, {path: "D:/n/b.jpg"}], async (p) => p + ".view", (seq, cur, src) => drawn.push([seq, cur, src]),
    esc, (e) => String(e));
  const shown = k.showViewerPhoto();
  await tick();
  const img = el.vImg;
  assert.equal(img._pending, "D:/n/b.jpg.view", "the new photo is asked for");
  k.redraw();   // P, the confidence slider or a resize while the image loads (they call drawLabels(++vSeq))
  assert.equal(drawn.length, 0, "no labels are drawn over the old photo while the new one loads");
  img.onload();
  await shown;
  assert.equal(img.src, "D:/n/b.jpg.view", "the new photo is on screen");
  assert.equal(drawn.length, 1, "its labels are drawn once it is in");
  assert.equal(drawn[0][0], drawn[0][1], "with the current label number, so drawLabels does not drop them");
  assert.equal(drawn[0][2], "D:/n/b.jpg.view");
});

test("1.0.0 gui-tester: a refused Solve again (restarted server) is said under the photo, not only in the Plate tab", () => {
  const body = between("async function resolveOne() {", "function resolveEnded(d) {");
  assert.match(body, /resolveSaid = path; drawResolve\(msg\); if \(viewerOn\(\) && vPath\(\) === path\) \$\("vNote"\)\.innerHTML = msg;/);
  assert.match(html, /\+\+vPhotoSeq; vImgBusy = false;/, "closing the viewer drops a photo still loading");
});
