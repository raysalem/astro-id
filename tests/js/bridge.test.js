// Bridge (postMessage v1) checks, no build step: `node --test tests/js/bridge.test.js`.
// Run from pytest by tests/test_facet_addon.py::test_bridge_js_under_node when node is installed.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const B = require(path.join(__dirname, "..", "..", "astro_id", "facet", "static", "bridge.js"));

const NONCE = "n0nce-ABCDEFGH-123";

function fakeWindows() {
  const listeners = [];
  const parent = { sent: [], postMessage(m, origin) { this.sent.push({ m, origin }); } };
  const win = { addEventListener(t, f) { if (t === "message") listeners.push(f); } };
  const deliver = (source, data) => listeners.forEach((f) => f({ source, data }));
  return { win, parent, deliver };
}

test("readNonce takes ?nonce= and refuses junk", () => {
  assert.equal(B.readNonce("?nonce=" + NONCE), NONCE);
  assert.equal(B.readNonce("?a=1&nonce=" + NONCE + "&b=2"), NONCE);
  assert.equal(B.readNonce(""), null);
  assert.equal(B.readNonce("?nonce=short"), null);
  assert.equal(B.readNonce("?nonce=has%20space%20xxxxxxx"), null);
  assert.equal(B.readNonce("?nonce=<script>alert(1)</script>"), null);
});

test("ready is posted to the parent with v, nonce and target *", () => {
  const { win, parent } = fakeWindows();
  const br = B.createBridge({ win, parent, nonce: NONCE });
  assert.equal(br.active, true);
  assert.equal(br.ready(), true);
  assert.deepEqual(parent.sent, [{ m: { type: "ready", v: 1, nonce: NONCE }, origin: "*" }]);
});

test("context is accepted only from window.parent with the matching nonce and v 1", () => {
  const { win, parent, deliver } = fakeWindows();
  const got = [];
  B.createBridge({ win, parent, nonce: NONCE, onContext: (c) => got.push(c) });
  const ctx = { type: "context", v: 1, nonce: NONCE, route: "/gallery", album_id: null, photo: null,
                selection: [], scope: { kind: "import", run_id: 12 } };
  deliver({}, ctx);                                            // another window
  deliver(parent, Object.assign({}, ctx, { nonce: "n0nce-ABCDEFGH-124" }));   // wrong nonce
  deliver(parent, Object.assign({}, ctx, { nonce: undefined }));
  deliver(parent, Object.assign({}, ctx, { v: 2 }));            // unknown version
  deliver(parent, Object.assign({}, ctx, { type: "show_photos" }));
  deliver(parent, "context");                                  // not an object
  assert.equal(got.length, 0);
  deliver(parent, ctx);
  assert.equal(got.length, 1);
  assert.deepEqual(got[0].scope, { kind: "import", run_id: "12" });
});

test("context is sanitised: unknown fields dropped, selection capped at 500", () => {
  const sel = Array.from({ length: 700 }, (_, i) => "//nas/p" + i + ".jpg");
  const c = B.sanitizeContext({ type: "context", v: 1, nonce: NONCE, route: "/", photo: "//nas/a.jpg",
                                selection: sel.concat([5, null, ""]), scope: { kind: "selection" },
                                token: "fct_secret", html: "<img onerror=x>" });
  assert.equal(c.selection.length, 500);
  assert.equal(c.token, undefined);
  assert.equal(c.html, undefined);
  assert.deepEqual(Object.keys(c).sort(), ["album_id", "locale", "photo", "route", "scope", "selection", "theme"]);
  assert.equal(B.sanitizeContext({ scope: { kind: "view", query: "x".repeat(3000) } }).scope, null);
  assert.equal(B.sanitizeContext({ scope: { kind: "delete_everything" } }).scope, null);
});

test("scope maps to the step-1 request: import run, view query, selection paths", () => {
  const base = { route: "/", album_id: null, photo: null, selection: [] };
  assert.deepEqual(B.scopeRequest(Object.assign({}, base, { scope: { kind: "import", run_id: "7" } }), "astro"),
                   { kind: "import", run_id: "7" });   // no category filter: the import's photos, all of them
  assert.equal(B.scopeRequest(Object.assign({}, base, { scope: { kind: "view", query: "?tag=moon" } })), null);
  assert.deepEqual(B.scopeRequest(Object.assign({}, base, { selection: ["a", "b"], scope: { kind: "selection" } })),
                   { kind: "selection", paths: ["a", "b"] });
  // a selection scope with nothing selected falls back to the photo being viewed
  assert.deepEqual(B.scopeRequest(Object.assign({}, base, { photo: "p", scope: { kind: "selection" } })),
                   { kind: "selection", paths: ["p"] });
  assert.equal(B.scopeRequest(Object.assign({}, base, { scope: { kind: "selection" } })), null);
  assert.equal(B.scopeRequest(Object.assign({}, base, { scope: null })), null);
  assert.equal(B.scopeRequest(null), null);
  // an unfiltered view (the whole library, or a page like Add-ons) is never a session scope
  assert.equal(B.scopeRequest(Object.assign({}, base, { scope: { kind: "view", query: "" } })), null);
  assert.equal(B.scopeRequest(Object.assign({}, base, { scope: { kind: "view", query: "?" } })), null);
  assert.equal(B.scopeRequest(Object.assign({}, base, { scope: { kind: "view", query: {} } })), null);
  const k1 = B.scopeKey({ kind: "import", run_id: "7" }), k2 = B.scopeKey({ kind: "import", run_id: "8" });
  assert.notEqual(k1, k2);
  assert.equal(B.scopeKey({ kind: "view", query: { a: 1 } }), B.scopeKey({ kind: "view", query: { a: 1 } }));
});

test("panel -> host messages: show_photos, open_photo, refresh, close", () => {
  const { win, parent } = fakeWindows();
  const br = B.createBridge({ win, parent, nonce: NONCE });
  br.showPhotos(["a", 3, "b"]);
  br.openPhoto("a");
  br.openPhoto("");
  br.refresh(["a"]);
  br.close();
  assert.deepEqual(parent.sent.map((s) => s.m), [
    { type: "show_photos", paths: ["a", "b"], v: 1, nonce: NONCE },
    { type: "open_photo", path: "a", v: 1, nonce: NONCE },
    { type: "refresh", paths: ["a"], v: 1, nonce: NONCE },
    { type: "close", v: 1, nonce: NONCE },
  ]);
  assert.ok(parent.sent.every((s) => s.origin === "*"));
});

test("without a nonce (standalone page) the bridge is inert", () => {
  const { win, parent, deliver } = fakeWindows();
  const got = [];
  const br = B.createBridge({ win, parent, nonce: null, onContext: (c) => got.push(c) });
  assert.equal(br.active, false);
  assert.equal(br.ready(), false);
  deliver(parent, { type: "context", v: 1, nonce: null, scope: { kind: "selection" } });
  assert.equal(parent.sent.length + got.length, 0);
  // top-level page (parent === window): inert as well
  const self = { addEventListener() {}, postMessage() { throw new Error("no"); } };
  assert.equal(B.createBridge({ win: self, parent: self, nonce: NONCE }).ready(), false);
});

test("api wrapper: X-Addon-Nonce on every request, no credentials, relative URLs only", async () => {
  const seen = [];
  const fetchFn = async (url, opt) => {
    seen.push({ url, opt });
    return { ok: true, status: 200, json: async () => ({ ok: 1 }), blob: async () => "BLOB" };
  };
  const api = B.makeApi(fetchFn, NONCE);
  assert.deepEqual(await api.call("api/state"), { ok: 1 });
  await api.call("api/scope", { kind: "import", run_id: "1" });
  assert.equal(await api.blob("api/thumb?path=x"), "BLOB");
  assert.equal(seen.length, 3);
  for (const s of seen) {
    assert.equal(s.opt.headers["X-Addon-Nonce"], NONCE);
    assert.equal(s.opt.credentials, "omit");
  }
  assert.equal(seen[1].opt.method, "POST");
  assert.equal(seen[1].opt.headers["Content-Type"], "application/json");
  for (const bad of ["/api/state", "http://evil/x", "//evil/x", "javascript:alert(1)"]) {
    await assert.rejects(api.call(bad), /relative URLs only/);
  }
  const failing = B.makeApi(async () => ({ ok: false, status: 403, json: async () => ({ error: "nope" }) }), NONCE);
  await assert.rejects(failing.call("api/state"), /nope/);
});

test("makeApi: Facet or the add-on restarted under the panel -> a plain 'reopen the panel' message", async () => {
  // add-on gone: Facet 404s the CORS preflight and fetch rejects with a bare TypeError
  // (one failed fetch is a hiccup, two in a row mean it is gone)
  const gone = B.makeApi(async () => { throw new TypeError("Failed to fetch"); }, NONCE);
  await assert.rejects(gone.call("api/save-config", {}), (e) => e.transient === true && !e.stale);
  await assert.rejects(gone.call("api/save-config", {}), (e) => e.stale === true && /restarted.*reopen the Astro panel/i.test(e.message));
  await assert.rejects(gone.blob("api/thumb?path=x"), /restarted/);
  // add-on back with a new panel table: this panel's nonce is stale (Facet's refusal says "detail")
  const stale = B.makeApi(async () => ({ ok: false, status: 403,
                                         json: async () => ({ detail: "Missing or stale panel nonce" }) }), NONCE);
  await assert.rejects(stale.call("api/job?after=0"), (e) => e.stale === true && /restarted.*reopen the Astro panel/i.test(e.message));
  // any other Facet refusal still shows its own detail
  const other = B.makeApi(async () => ({ ok: false, status: 400, json: async () => ({ detail: "Invalid path" }) }), NONCE);
  await assert.rejects(other.call("api/state"), /Invalid path/);
});

test("constEq compares in full", () => {
  assert.equal(B.constEq("abc", "abc"), true);
  assert.equal(B.constEq("abc", "abd"), false);
  assert.equal(B.constEq("abc", "ab"), false);
  assert.equal(B.constEq(undefined, "ab"), false);
});

test("openMap posts only the two fixed site keys, never a URL", () => {
  const { win, parent } = fakeWindows();
  const br = B.createBridge({ win, parent, nonce: NONCE });
  assert.equal(br.openMap("earth"), true);
  assert.equal(br.openMap("maps"), true);
  for (const bad of ["https://evil.example/", "toString", "__proto__", "", undefined, 1]) {
    assert.equal(br.openMap(bad), false);
  }
  assert.deepEqual(parent.sent.map((s) => s.m), [
    { type: "open_map", site: "earth", v: 1, nonce: NONCE },
    { type: "open_map", site: "maps", v: 1, nonce: NONCE },
  ]);
  assert.deepEqual(Object.keys(B.MAP_SITES).sort(), ["earth", "maps"]);
});

test("annotationView posts {type: annotation_view, view} with v and nonce (§6c)", () => {
  const { win, parent } = fakeWindows();
  const br = B.createBridge({ win, parent, nonce: NONCE });
  const view = { visible: true, groups: { constellation: true, star: false }, score: 70, metrics: { mag: 4.5 },
                 show_scores: true };
  assert.equal(br.annotationView(view), true);
  assert.deepEqual(parent.sent, [{ m: { type: "annotation_view", view, v: 1, nonce: NONCE }, origin: "*" }]);
});

test("annotation_view is sanitised: hidden by default, unknown keys and bad types dropped", () => {
  assert.deepEqual(B.sanitizeView(undefined), { visible: false });
  assert.deepEqual(B.sanitizeView({ visible: "yes", source: "other-addon", html: "<b>" }), { visible: false });
  const v = B.sanitizeView({ visible: 1, groups: { planet: true, "bad key!": true, star: "no" }, score: "70",
                             metrics: { mag: 6, evil: "x", "__proto__ x": 1 }, show_scores: "true", show_members: false });
  assert.deepEqual(v, { visible: false, groups: { planet: true }, metrics: { mag: 6 }, show_members: false });
  assert.deepEqual(B.sanitizeView({ score: null }), { visible: false, score: null });
  assert.deepEqual(B.sanitizeView({ score: Infinity }), { visible: false });
});

test("annotationView is inert without a nonce (standalone page)", () => {
  const { win, parent } = fakeWindows();
  const br = B.createBridge({ win, parent, nonce: null });
  assert.equal(br.annotationView({ visible: true }), false);
  assert.equal(parent.sent.length, 0);
});

test("facetTarget: what Facet shows, as one thing to load (selection > album > open photo's folder > import > folder filter)", () => {
  const base = { route: "/", album_id: null, photo: null, selection: [], scope: null };
  const ctx = (o) => Object.assign({}, base, o);
  // the open photo's folder, Facet's own separator kept, ending in one
  const w = B.facetTarget(ctx({ route: "/photo", photo: "\\\\nas\\Photos\\2026\\astro\\DSC07612.JPG" }));
  assert.deepEqual(w, { kind: "folder", key: "folder:\\\\nas\\Photos\\2026\\astro\\", prefix: "\\\\nas\\Photos\\2026\\astro\\", name: "astro" });
  assert.equal(B.facetTarget(ctx({ photo: "/p/night/A1.JPG" })).prefix, "/p/night/");
  // the album being viewed wins over an open-photo-less view
  assert.deepEqual(B.facetTarget(ctx({ route: "/album/6", album_id: 6, scope: { kind: "view", query: "" } })),
                   { kind: "album", key: "album:6", album_id: 6 });
  // ticked photos win
  const sel = B.facetTarget(ctx({ album_id: 6, selection: ["a", "b"], scope: { kind: "selection" } }));
  assert.equal(sel.kind, "selection"); assert.deepEqual(sel.paths, ["a", "b"]);
  // the import the panel was opened from
  assert.deepEqual(B.facetTarget(ctx({ scope: { kind: "import", run_id: "7" } })), { kind: "import", key: "import:7", run_id: "7" });
  // a gallery opened on a folder filter (query string or object, or the scope's own path_prefix)
  assert.equal(B.facetTarget(ctx({ scope: { kind: "view", query: "path_prefix=%2Fp%2Fnight&sort=date" } })).prefix, "/p/night/");
  assert.equal(B.facetTarget(ctx({ scope: { kind: "view", query: { path_prefix: "C:\\x\\astro" } } })).prefix, "C:\\x\\astro\\");
  assert.equal(B.facetTarget(ctx({ scope: { kind: "view", path_prefix: "/q/" } })).name, "q");
  // nothing specific: the whole library is never offered
  assert.equal(B.facetTarget(ctx({ scope: { kind: "view", query: "sort=date" } })), null);
  assert.equal(B.facetTarget(ctx({})), null);
  assert.equal(B.facetTarget(null), null);
  assert.equal(B.folderOfPath("noslash.jpg"), null);
});

test("a photo opened from an album: the album viewed last is offered, with the folder as the fallback", () => {
  const ctx = { route: "/photo", album_id: null, photo: "/p/night/A1.JPG", selection: [], scope: null };
  const t = B.facetTarget(ctx, 6);
  assert.equal(t.kind, "album"); assert.equal(t.album_id, 6); assert.equal(t.photo, "/p/night/A1.JPG");
  assert.deepEqual(t.folder, { kind: "folder", key: "folder:/p/night/", prefix: "/p/night/", name: "night" });
  assert.equal(B.facetTarget(ctx, null).kind, "folder");                 // no album viewed: the folder
  // an album route with an auxiliary outlet still names the album (Facet's albumIdOf misses it)
  assert.equal(B.albumOf({ route: "/album/42(aux:photo)", album_id: null }), 42);
  assert.equal(B.albumOf({ route: "/album/7", album_id: 7 }), 7);
  assert.equal(B.albumOf({ route: "/photo", album_id: null }), null);
  assert.equal(B.facetTarget({ route: "/album/42(aux:photo)", album_id: null, photo: null, selection: [], scope: null }).album_id, 42);
});

test("sanitizeContext keeps a scope's path_prefix string only", () => {
  assert.equal(B.sanitizeContext({ scope: { kind: "view", query: "", path_prefix: "/p/" } }).scope.path_prefix, "/p/");
  assert.equal("path_prefix" in B.sanitizeContext({ scope: { kind: "import", run_id: "1", path_prefix: 5 } }).scope, false);
});

test("makeApi: a transient network error is not 'restarted'; the next good answer resets the count", async () => {
  let n = 0;
  const flaky = B.makeApi(async () => {
    n += 1;
    if (n === 1 || n === 3) throw new TypeError("Failed to fetch");
    return { ok: true, status: 200, json: async () => ({ ok: n }) };
  }, NONCE);
  await assert.rejects(flaky.call("api/job?after=0"), (e) => e.transient === true && /trying again/i.test(e.message));
  assert.deepEqual(await flaky.call("api/job?after=0"), { ok: 2 });
  await assert.rejects(flaky.call("api/job?after=0"), (e) => e.transient === true);   // not two in a row
});

test("compareVersions orders the page/server contract versions", () => {
  assert.equal(B.compareVersions("2026-11-12.5", "2026-11-12.5"), 0);
  assert.equal(B.compareVersions("2026-11-12.6", "2026-11-12.5"), 1);
  assert.equal(B.compareVersions("2026-11-12.5", "2026-11-13"), -1);
  assert.equal(B.compareVersions("2026-11-12.10", "2026-11-12.9"), 1);
  assert.equal(B.compareVersions(undefined, "2026-11-12.5"), 0);
});

test("makePoller never runs two polls at once, and stops when fn returns false", async () => {
  let inflight = 0, maxInflight = 0, calls = 0;
  const p = B.makePoller(async () => {
    inflight += 1; maxInflight = Math.max(maxInflight, inflight); calls += 1;
    await new Promise((r) => setTimeout(r, 15));   // a poll slower than the interval
    inflight -= 1;
    return calls < 4;
  }, 2);
  assert.equal(p.start(), true);
  assert.equal(p.start(), false);                  // already running
  for (let i = 0; i < 100 && p.running; i++) await new Promise((r) => setTimeout(r, 20));   // wait for the stop, not a fixed 200 ms (slow CI timers)
  assert.equal(calls, 4); assert.equal(maxInflight, 1); assert.equal(p.running, false);
  const q = B.makePoller(async () => { throw new Error("boom"); }, 2);   // a throwing fn keeps the loop alive
  q.start(); await new Promise((r) => setTimeout(r, 30)); assert.equal(q.running, true); q.stop();
  assert.equal(q.running, false);
});

test("loadState: nothing / empty / current / other / away, and the transition when Facet moves albums", () => {
  const ctx = (o) => B.sanitizeContext(Object.assign({ route: "/", album_id: null, photo: null, selection: [], scope: null }, o));
  const a6 = B.facetTarget(ctx({ route: "/album/6", album_id: 6 })), a7 = B.facetTarget(ctx({ route: "/album/7", album_id: 7 }));
  assert.equal(B.loadState(a6, ""), "nothing");
  assert.equal(B.loadState(null, ""), "empty");
  assert.equal(B.loadState(a6, a6.key), "current");
  assert.equal(B.loadState(a7, a6.key), "other");        // loaded 6, Facet now shows 7
  assert.equal(B.loadState(null, a6.key), "away");       // loaded 6, Facet on the Albums list
  assert.equal(B.loadState(a6, a6.key), "current");      // and back
});

test("nextLastAlbum: remembered for a photo opened from an album, forgotten when the user leaves albums/photos", () => {
  const ctx = (o) => B.sanitizeContext(Object.assign({ route: "/", album_id: null, photo: null, selection: [], scope: null }, o));
  assert.equal(B.nextLastAlbum(ctx({ route: "/album/6", album_id: 6 }), null), 6);
  assert.equal(B.nextLastAlbum(ctx({ route: "/photo", photo: "/p/a.jpg" }), 6), 6);       // photo opened from the album
  assert.equal(B.nextLastAlbum(ctx({ route: "/albums" }), 6), null);                       // Albums list: forgotten
  assert.equal(B.nextLastAlbum(ctx({ route: "/addons" }), 6), null);
  assert.equal(B.nextLastAlbum(ctx({ route: "/album/9", album_id: 9 }), 6), 9);            // another album replaces it
  assert.equal(B.nextLastAlbum(ctx({ route: "/photo", photo: "/p/a.jpg" }), null), null);
  // the stale memory no longer turns a folder photo into the old album
  assert.equal(B.facetTarget(ctx({ route: "/photo", photo: "/p/a.jpg" }), B.nextLastAlbum(ctx({ route: "/albums" }), 6)).kind, "folder");
});

// ---------------------------------------------------------------- self-update (B-P8) ---
const U = (u) => Object.assign({supported: true, boot: "b0", code_changed: false, busy: null, unsaved: false, disk_page_version: "2026-11-14.2"}, u);

test("updatePlan: restart when the add-on's code changed or the page is newer; never for the same code", () => {
  assert.deepEqual(B.updatePlan({page_version: "2026-11-14.2", update: U({})}, "2026-11-14.2", {}), {action: "none"});
  assert.equal(B.updatePlan({page_version: "2026-11-14.1", update: U({code_changed: true})}, "2026-11-14.2", {}).action, "restart");
  assert.equal(B.updatePlan({page_version: "2026-11-14.2", update: U({code_changed: true})}, "2026-11-14.2", {}).action, "restart");
  // two restarts that did not bring the page's code: stop trying, say the two clicks
  const p = B.updatePlan({page_version: "2026-11-14.1", update: U({code_changed: true})}, "2026-11-14.2", {restarts: 2});
  assert.equal(p.action, "manual");
  assert.equal(p.message, B.UPDATE_MANUAL);
  // ...but a python-only change that keeps "changed" does not nag
  assert.equal(B.updatePlan({page_version: "2026-11-14.2", update: U({code_changed: true})}, "2026-11-14.2", {restarts: 2}).action, "none");
});

test("updatePlan: busy -> wait with the run named; unsaved results only matter when this page will reload", () => {
  const w = B.updatePlan({page_version: "2026-11-14.1", update: U({code_changed: true, busy: "solve"})}, "2026-11-14.2", {});
  assert.deepEqual(w, {action: "wait", busy: "solve", message: "Astro will update after this solve."});
  assert.equal(B.updatePlan({page_version: "2026-11-14.1", update: U({code_changed: true, busy: "export"})}, "2026-11-14.2", {}).message,
               "Astro will update after this export.");
  // page = disk: no reload after the restart, the add-on carries the results over -> restart now
  assert.equal(B.updatePlan({page_version: "2026-11-14.1", update: U({code_changed: true, unsaved: true})}, "2026-11-14.2", {}).action, "restart");
  // page older than disk: it reloads after, which would hide them -> save first
  assert.equal(B.updatePlan({page_version: "2026-11-14.1", update: U({code_changed: true, unsaved: true})}, "2026-11-14.1", {}).busy, "unsaved");
});

test("updatePlan: add-on newer than the page -> reload once; an old add-on -> manual", () => {
  assert.deepEqual(B.updatePlan({page_version: "2026-11-15.1", update: U({})}, "2026-11-14.2", {}), {action: "reload"});
  const again = B.updatePlan({page_version: "2026-11-15.1", update: U({})}, "2026-11-14.2", {reloaded: true});
  assert.equal(again.action, "manual");
  assert.equal(again.message, B.UPDATE_REOPEN);
  // a server from before self-update: no `update` block, maybe no page_version at all
  assert.equal(B.updatePlan({}, "2026-11-14.2", {}).message, B.UPDATE_MANUAL);
  assert.equal(B.updatePlan({page_version: "2026-11-14.1"}, "2026-11-14.2", {}).action, "manual");
  assert.equal(B.updatePlan({page_version: "2026-11-14.1", update: U({supported: false})}, "2026-11-14.2", {}).action, "manual");
});

test("restartRefused maps the server's reasons", () => {
  assert.equal(B.restartRefused({restart: false, reason: "busy", busy: "export"}).message, "Astro will update after this export.");
  assert.equal(B.restartRefused({restart: false, reason: "busy", busy: "save"}).message, "Astro will update after this save.");
  assert.equal(B.restartRefused({restart: false, reason: "busy", busy: "undo"}).message, "Astro will update after this undo.");
  assert.equal(B.restartRefused({restart: false, reason: "unsaved"}).message, "Astro will update after you save these results to Facet.");
  assert.equal(B.restartRefused({restart: false, reason: "unsupported"}).action, "manual");
  assert.equal(B.restartRefused({restart: false, reason: "current"}).action, "none");
  assert.deepEqual(B.restartRefused({restart: false, reason: "update_failed", update_failed: {reason: "x"}}),
                   {action: "failed", message: B.UPDATE_FAILED});
  assert.deepEqual(B.restartRefused({restart: false, reason: "pending"}), {action: "pending"});
});

test("updatePlan (B-P10): failed trial -> calm line; settling -> quiet; keeper fallback -> its own line; never manual", () => {
  const f = {reason: "did not start (exit code 1): SyntaxError: invalid syntax", at: "2026-11-15T10:00:00"};
  assert.deepEqual(B.updatePlan({page_version: "2026-11-14.2", update: U({update_failed: f})}, "2026-11-14.2", {}),
                   {action: "failed", message: "An update to Astro is not ready yet; still running the previous version."});
  // page newer than the add-on but the new code failed: still the calm line (not "click Stop, then Open")
  assert.equal(B.updatePlan({page_version: "2026-11-14.1", update: U({update_failed: f})}, "2026-11-14.2", {}).action, "failed");
  assert.equal(B.updatePlan({page_version: "2026-11-14.1", update: U({pending: true})}, "2026-11-14.2", {}).action, "pending");
  assert.equal(B.updatePlan({page_version: "2026-11-14.2", update: U({pending: true})}, "2026-11-14.2", {}).action, "pending");
  // the add-on is newer than this page: reload wins (the reloaded page sees the rest)
  assert.equal(B.updatePlan({page_version: "2026-11-15.1", update: U({update_failed: f})}, "2026-11-14.2", {}).action, "reload");
  // ready wins over a stale pending flag
  assert.equal(B.updatePlan({page_version: "2026-11-14.2", update: U({code_changed: true, pending: true})}, "2026-11-14.2", {}).action, "restart");
  const fb = B.updatePlan({page_version: "", update: U({fallback: true, update_failed: f})}, "2026-11-14.2", {});
  assert.equal(fb.action, "failed");
  assert.equal(fb.message, "An update to Astro did not start; Astro will try again as soon as its files change.");
  for (const m of [B.UPDATE_FAILED, B.UPDATE_BROKEN]) assert.ok(!/Stop|Open/.test(m));
});

test("waitForBoot: waits through errors and the old process, gives up at the timeout", async () => {
  let t = 0;
  const o = {sleep: async () => { t += 500; }, now: () => t, timeoutMs: 5000};
  const seq = [new Error("x"), {update: {boot: "old"}}, {update: {boot: "new"}}];
  const got = await B.waitForBoot(async () => { const s = seq.shift(); if (s instanceof Error) throw s; return s; }, "old", o);
  assert.equal(got.update.boot, "new");
  t = 0;
  assert.equal(await B.waitForBoot(async () => ({update: {boot: "old"}}), "old", o), null);
  assert.ok(t >= 5000);
});

test("reloadUrl keeps the nonce and marks the reload once", () => {
  assert.equal(B.reloadUrl("http://h/addons/astro-id/ui/?nonce=abc"), "http://h/addons/astro-id/ui/?nonce=abc&astro_reloaded=1");
  assert.equal(B.reloadUrl("http://h/ui/?nonce=abc&astro_reloaded=1"), "http://h/ui/?nonce=abc&astro_reloaded=1");
  assert.equal(B.reloadUrl("http://h/ui/"), "http://h/ui/?astro_reloaded=1");
  assert.equal(B.reloadUrl("http://h/ui/?nonce=a#x"), "http://h/ui/?nonce=a&astro_reloaded=1#x");
});

// B-P9: the set the add-on already holds becomes the page's load variables on open/reload/restart.
test("restoredLoad: a held album -> its key, label, album, Reload body and the album as 'viewed last'", () => {
  const r = B.restoredLoad({key: "album:6", label: "Album Astro test (fixed)", album: {id: 6, name: "Astro test (fixed)"},
                            via: "photos", body: {album_id: 6}});
  assert.equal(r.loadedKey, "album:6");
  assert.equal(r.loadedLabel, "Album Astro test (fixed)");
  assert.deepEqual(r.loadedAlbum, {id: 6, name: "Astro test (fixed)"});
  assert.deepEqual(r.lastManual, [{album_id: 6}, "Album Astro test (fixed)", {id: 6, name: "Astro test (fixed)"}, "album:6"]);
  assert.equal(r.scopeReq, null);
  assert.equal(r.lastAlbumId, 6);
});

test("restoredLoad: a held scope (import) reloads through its scope; nothing held -> null", () => {
  const r = B.restoredLoad({key: "import:7", label: "Import #7", album: null, via: "scope", body: {kind: "import", run_id: "7"}});
  assert.deepEqual(r.scopeReq, {kind: "import", run_id: "7"});
  assert.equal(r.lastManual, null);
  assert.equal(r.lastAlbumId, null);
  assert.equal(B.restoredLoad(null), null);
  assert.equal(B.restoredLoad({key: ""}), null);
  assert.equal(B.restoredLoad({label: "x"}), null);
});

test("offsetFromClocks: true time minus what the camera shows, to the minute, in the engine's format", () => {
  const t = (s) => new Date(s).getTime();                     // local wall time, like the page's "now"
  assert.equal(B.offsetFromClocks(t("2026-11-09T08:11:00"), "2019-11-06 21:03"), "+2559d11h08m");
  assert.equal(B.offsetFromClocks(t("2026-11-09T08:11:20"), "2026-11-09T08:11"), "+00m");
  assert.equal(B.offsetFromClocks(t("2026-11-09T08:11:00"), "2026-11-09 09:16:00"), "-1h05m");
  assert.equal(B.offsetFromClocks(t("2026-11-09T08:11:00"), "2026-11-08 08:11"), "+1d0h00m");
  assert.equal(B.offsetFromClocks(t("2026-11-09T08:11:00"), "yesterday"), null);
  assert.equal(B.offsetFromClocks(NaN, "2026-11-09 08:11"), null);
});

test("medianGps: median per part, stray fix ignored, photos without GPS skipped", () => {
  const m = B.medianGps([[32.614, -116.333, 1098], null, [32.615, -116.332], [10, 10, 5], [32.6141, -116.3331, 1100],
    [32.6142, -116.3332, 1099]]);
  assert.deepEqual(m, {lat: 32.6141, lon: -116.333, elev: 1098.5, count: 5});
  assert.deepEqual(B.medianGps([[1, 2]]), {lat: 1, lon: 2, elev: null, count: 1});
  assert.equal(B.medianGps([null, undefined, [91, 0], ["a", 1]]), null);
  assert.equal(B.medianGps(null), null);
});

test("version id (owner 2026-12-06): name-X.Y.Z-sha, '+' = uncommitted, no sha outside a checkout", () => {
  assert.equal(B.versionLabel({version: "0.4.0", date: "2026-12-06", branch: "round2-hunt2", commit: "f13e5cb"}), "astro-id-0.4.0-f13e5cb");
  assert.equal(B.versionLabel({version: "0.4.0", date: "2026-12-06", branch: "x", commit: "abc1234+"}), "astro-id-0.4.0-abc1234+");
  assert.equal(B.versionLabel({version: "0.4.0", branch: null, commit: null}), "astro-id-0.4.0");
  assert.equal(B.versionLabel({version: "0.4.0", commit: "<b>"}), "astro-id-0.4.0");
  assert.equal(B.versionLabel(null), "");
  assert.equal(B.versionLabel({version: 3}), "");
  // the commit stays for maintainers, in Help
  assert.equal(B.buildLabel({version: "0.3.0", branch: "standalone", commit: "abc1234+"}), "0.3.0 · standalone@abc1234+");
  assert.equal(B.buildLabel({version: "0.3.0", branch: "HEAD", commit: "abc1234"}), "0.3.0 · abc1234");
});

test("T03: offsetMinutes reads what parse_offset reads and refuses the rest (a typo never becomes the setup)", () => {
  assert.equal(B.offsetMinutes("+2559d11h08m"), 2559 * 1440 + 11 * 60 + 8);
  assert.equal(B.offsetMinutes("-1h30m"), -90);
  assert.equal(B.offsetMinutes("90m"), 90);
  assert.equal(B.offsetMinutes("2559d 11:08"), 2559 * 1440 + 668);
  assert.equal(B.offsetMinutes("-00:30"), -30);
  for (const z of ["", "0", "+0", "  "]) assert.equal(B.offsetMinutes(z), 0, JSON.stringify(z));
  for (const bad of ["abc", "2559", "+1x", "1h-2m"]) assert.equal(B.offsetMinutes(bad), null, bad);
});

test("T01: zeroOffset: empty, 0 and all-zero offsets are 'camera clock right'", () => {
  for (const z of ["", "0", "+0", "+00m", "0d0h0m", "-00:00"]) assert.equal(B.zeroOffset(z), true, z);
  for (const nz of ["+1m", "-1h", "2559d"]) assert.equal(B.zeroOffset(nz), false, nz);
});

test("D01: the standalone 'not answering' words name astro-id serve, never Facet or the add-on", () => {
  assert.match(B.STALE_LOCAL, /Start astro-id serve again; this page picks it up by itself\./);
  assert.doesNotMatch(B.STALE_LOCAL, /Facet|add-on|panel/i);
  // #30: while it is down the page recovers by itself, so only the locked page (markStale) asks for a refresh
  assert.doesNotMatch(B.STALE_LOCAL, /refresh/i);
  assert.match(B.STALE_LOCKED_LOCAL, /Start astro-id serve again, then refresh this page/);
  assert.doesNotMatch(B.STALE_LOCKED_LOCAL, /Facet|add-on|panel/i);
});

test("theme: a context or a theme message may name dark or light; anything else is ignored", () => {
  const { win, parent, deliver } = fakeWindows();
  const themes = [], got = [];
  B.createBridge({ win, parent, nonce: NONCE, onContext: (c) => got.push(c), onTheme: (t) => themes.push(t) });
  const ctx = { type: "context", v: 1, nonce: NONCE, route: "/", album_id: null, photo: null, selection: [], scope: null };
  deliver(parent, ctx);                                          // no theme: nothing to apply, prefers-color-scheme stays
  assert.deepEqual(themes, []);
  assert.equal(got[0].theme, null);
  deliver(parent, Object.assign({}, ctx, { theme: "dark" }));
  assert.deepEqual(themes, ["dark"]);
  assert.equal(got[1].theme, "dark");
  deliver(parent, { type: "theme", v: 1, nonce: NONCE, theme: "light" });
  deliver(parent, { type: "theme", v: 1, nonce: NONCE, theme: "<b>" });          // not a theme
  deliver(parent, { type: "theme", v: 1, nonce: "n0nce-ABCDEFGH-124", theme: "dark" });   // wrong nonce
  deliver({}, { type: "theme", v: 1, nonce: NONCE, theme: "dark" });                      // not the parent
  assert.deepEqual(themes, ["dark", "light"]);
  assert.equal(B.themeOf("blue"), null);
});

test("albumWhat: no placeholder name; the list or the count answer gives the real one", () => {
  assert.equal(B.albumWhat([], 6, undefined), null);                       // list still in flight: "this album"
  assert.equal(B.albumWhat([{ id: 5, name: "Other" }], 6, { name: "" }), null);
  assert.equal(B.albumWhat([{ id: 6, name: "Night sky" }], "6", undefined), "Night sky");
  assert.equal(B.albumWhat([], 6, { name: "From count" }), "From count");
  assert.equal(B.albumWhat([{ id: 6, name: "  " }], 6, undefined), null);
});

test("restoredLoad drops a placeholder album label an older build kept", () => {
  const r = B.restoredLoad({ key: "album:6", label: "Album #6", via: "manual", body: { album_id: 6 }, album: { id: 6, name: "#6" } });
  assert.equal(r.loadedLabel, "this album");
  assert.equal(r.loadedAlbum.name, "");
  assert.equal(B.restoredLoad({ key: "album:6", label: "Album Night", album: { id: 6, name: "Night" } }).loadedLabel, "Album Night");
});

test("restoredLoad keeps a real all-digit album name; only '#<id>' is a placeholder", () => {
  const r = B.restoredLoad({ key: "album:6", label: "Album 2024", album: { id: 6, name: "2024" }, body: { album_id: 6 } });
  assert.equal(r.loadedAlbum.name, "2024");
  assert.equal(r.loadedLabel, "Album 2024");
  assert.equal(B.restoredLoad({ key: "album:6", label: "Album #6", album: { id: 6, name: "#6" } }).loadedAlbum.name, "");
});

test("healLoad: a held placeholder album is named from the list; until then nothing may be sent", () => {
  const r = B.restoredLoad({ key: "album:6", label: "Album #6", via: "manual", body: { album_id: 6 }, album: { id: 6, name: "#6" } });
  assert.equal(r.lastManual[1], "this album");
  const held = { label: r.lastManual[1], album: r.lastManual[2], key: r.lastManual[3], body: r.lastManual[0] };
  assert.equal(B.healLoad(held, []), null);
  assert.deepEqual(B.healLoad(held, [{ id: 6, name: "Night" }]), [{ album_id: 6 }, "Album Night", { id: 6, name: "Night" }, "album:6"]);
});

test("address decision 2026-12-05: the standalone page (no nonce) sends its same-origin access cookie; the add-on never does", async () => {
  const seen = [];
  const api = B.makeApi(async (url, opt) => { seen.push(opt); return { ok: true, status: 200, json: async () => ({}) }; }, "");
  await api.call("api/state"); await api.call("api/solve", {}); await api.blob("api/thumb?path=x").catch(() => {});
  assert.ok(seen.length >= 2 && seen.every((o) => o.credentials === "same-origin"));
});

test("makeApi (bug hunt 2, R2-02): the standalone page names its tab on every request; a tab refusal is marked", async () => {
  let seen = null;
  const api = B.makeApi(async (u, o) => { seen = o.headers; return { ok: false, status: 409, json: async () => ({ error: "astro-id is open in another tab now: use that tab.", tab: true }) }; }, "", "astro-id-tab-1");
  await assert.rejects(api.call("api/solve", {}), (e) => e.tab === true && /another tab/.test(e.message));
  assert.equal(seen["X-Astro-Tab"], "astro-id-tab-1");
  const facet = B.makeApi(async (u, o) => { seen = o.headers; return { ok: true, status: 200, json: async () => ({}) }; }, NONCE, "astro-id-tab-1");
  await facet.call("api/state");
  assert.equal(seen["X-Astro-Tab"], undefined);
});

test("makeApi.bye (0.3.3): a keepalive POST with the tab header, fire and forget; a failure is ignored", async () => {
  const seen = [];
  const api = B.makeApi(async (u, o) => { seen.push([u, o]); throw new Error("closed"); }, "", "astro-id-tab-x");
  assert.equal(api.bye("api/local/tab", {release: "astro-id-tab-x"}), undefined);
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(seen.length, 1);
  const [u, o] = seen[0];
  assert.equal(u, "api/local/tab");
  assert.equal(o.method, "POST"); assert.equal(o.keepalive, true); assert.equal(o.credentials, "same-origin");
  assert.equal(o.headers["X-Astro-Tab"], "astro-id-tab-x");
  assert.deepEqual(JSON.parse(o.body), {release: "astro-id-tab-x"});
  assert.doesNotThrow(() => api.bye("http://elsewhere/x", {}));   // relative URLs only: refused, never thrown at a closing page
  assert.equal(seen.length, 1);
  // a cut-off bye is not a failed fetch: the next real call that fails once is still a hiccup, not "stale"
  const err = await api.call("api/state").catch((e) => e);
  assert.equal(err.transient, true); assert.notEqual(err.stale, true);
});

test("folderMix (0.12.19): cameras by photo count and nights (a time before noon belongs to the evening before)", () => {
  // the owner's folder: 6 cameras on 6 nights; photos without a time or a typed Facet date do not count
  const rows = [
    {camera: "NIKON D5500", date_taken: "2019:06:23 23:30:01"}, {camera: "NIKON D300", date_taken: "2012:04:11 21:53:52"},
    {camera: "Panasonic DC-G9", date_taken: "2021:03:08 19:29:38"}, {camera: "KODAK C183", date_taken: "2017:01:30 22:04:18"},
    {camera: "SAMSUNG NX210", date_taken: "2019:10:23 00:33:29"}, {camera: "ZWO ASI533MC-Pro", date_taken: "2025:05:26 23:58:02"},
    {date_taken: null}, {camera: "X", date_taken: "2020:01:01 22:00:00", date_manually_set: true}];
  const m = B.folderMix(rows);
  assert.equal(m.cameras.length, 6); assert.equal(m.nights, 6);
  const one = B.folderMix([{camera: "A", date_taken: "2026:08:12 21:00:00"}, {camera: "A", date_taken: "2026:08:13 03:10:00"},
    {camera: "B", date_taken: "2026:08:12 23:00:00"}, {camera: "B", date_taken: "2026:08:12 23:05:00"}, {camera: "B", date_taken: "2026:08:12 23:09:00"}]);
  assert.deepEqual(one, {cameras: [{name: "B", n: 3}, {name: "A", n: 2}], nights: 1}, "past midnight is the same night");
  assert.deepEqual(B.folderMix(null), {cameras: [], nights: 0});
});

test("makeApi.blob (B-P30): a request the page cancelled is no failed fetch; two of them never mark the server stopped", async () => {
  let sent = null;
  const api = B.makeApi(async (u, o) => { sent = o; if (o.signal && o.signal.aborted) throw new Error("The operation was aborted."); return { ok: true, status: 200, blob: async () => "png" }; }, "");
  assert.equal(await api.blob("api/thumb?path=x"), "png");
  assert.equal(sent.signal, undefined, "no signal unless one is given");
  const ab = new AbortController(); ab.abort();
  for (let i = 0; i < 3; i++) await assert.rejects(api.blob("api/thumb?path=x", ab.signal), (e) => e.aborted === true && !e.stale && !e.transient);
  assert.equal(sent.signal, ab.signal);
  const down = B.makeApi(async () => { throw new Error("Failed to fetch"); }, "");
  await assert.rejects(down.blob("api/thumb?path=x"), (e) => e.transient === true);   // a real failure still counts
});
