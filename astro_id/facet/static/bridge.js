/* astro-id <-> Facet bridge, postMessage v1 (PLUGIN_BOUNDARY.md v0.2 §8).
 *
 * The panel runs in a null-origin sandboxed iframe: no storage, no cookies, no popups, no downloads, no form
 * submits. The per-open nonce arrives once in the document URL (?nonce=) and is kept in memory only; every fetch
 * to the add-on backend (through Facet's proxy) carries it as X-Addon-Nonce. Messages from the host are accepted
 * only when event.source is window.parent and the nonce matches.
 *
 * Plain ES2017, no build step. The page inlines this file; Node's test runner loads it with require().
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.AstroBridge = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const V = 1;
  const MAX_SELECTION = 500;
  const MAX_QUERY = 2048;
  const NONCE_RE = /^[A-Za-z0-9_\-.~]{8,256}$/;
  /* open_map: the host opens one of these fixed sites in a new tab (the sandbox forbids popups); a key, never a URL. */
  const MAP_SITES = {earth: "https://earth.google.com/web/", maps: "https://www.google.com/maps/"};

  function readNonce(search) {
    let n = null;
    try { n = new URLSearchParams(search || "").get("nonce"); } catch (e) { return null; }
    return n && NONCE_RE.test(n) ? n : null;
  }

  function constEq(a, b) {
    if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
    let d = 0;
    for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
    return d === 0;
  }

  function strList(x, max) {
    return Array.isArray(x) ? x.filter((p) => typeof p === "string" && p).slice(0, max) : [];
  }

  /* Facet may name its colour theme in a context, or in a {type: "theme"} message: "dark" or "light". Anything
   * else is ignored (null), and the panel keeps following prefers-color-scheme. */
  function themeOf(x) { return x === "dark" || x === "light" ? x : null; }

  /* Facet's UI language (PLUGIN_BOUNDARY.md §8 `locale`, BCP 47 such as "fr" or "zh-CN"), or null. The panel follows
   * it unless the user picked a language in the panel's own menu (i18n.js). */
  const LOCALE_RE = /^[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{1,8}){0,3}$/;
  function localeOf(x) { return typeof x === "string" && LOCALE_RE.test(x) ? x : null; }

  /* Keep only the fields spec §8 defines; anything else the host sends is dropped. */
  function sanitizeContext(d) {
    const s = d.scope && typeof d.scope === "object" ? d.scope : {};
    let scope = null;
    if (s.kind === "import" && (typeof s.run_id === "string" || typeof s.run_id === "number")) {
      scope = {kind: "import", run_id: String(s.run_id)};
    } else if (s.kind === "view") {
      const q = s.query;
      if (typeof q === "string" && q.length <= MAX_QUERY) scope = {kind: "view", query: q};
      else if (q && typeof q === "object" && JSON.stringify(q).length <= MAX_QUERY) scope = {kind: "view", query: q};
      else if (q == null) scope = {kind: "view", query: ""};
    } else if (s.kind === "selection") {
      scope = {kind: "selection"};
    }
    // Facet's PanelScope may name the folder the panel was opened on (optional, spec v0.3).
    if (scope && typeof s.path_prefix === "string" && s.path_prefix && s.path_prefix.length <= 4096) {
      scope.path_prefix = s.path_prefix;
    }
    return {
      route: typeof d.route === "string" ? d.route : null,
      album_id: d.album_id == null ? null : d.album_id,
      photo: typeof d.photo === "string" && d.photo ? d.photo : null,
      selection: strList(d.selection, MAX_SELECTION),
      scope: scope,
      theme: themeOf(d.theme),
      locale: localeOf(d.locale),
    };
  }

  /* The name an album is shown and loaded under: its entry in the album list, else the name an api/count answer
   * gave, else null. Never a placeholder such as "#6": until the name is known the panel says "this album" and
   * the load button waits, so a placeholder is never sent as a label or kept. */
  const UNNAMED_ALBUM = "this album";   // shown until the name is known; the Load button waits
  function albumWhat(albums, id, counted) {
    const a = (albums || []).find((x) => Number(x.id) === Number(id));
    const name = a && a.name ? a.name : counted && counted.name ? counted.name : "";
    return typeof name === "string" && name.trim() ? name : null;
  }

  /* Bridge context -> the backend's step-1 request (POST api/scope), or null when there is nothing to load. */
  function scopeRequest(ctx, category) {
    if (!ctx || !ctx.scope) return null;
    const s = ctx.scope;
    if (s.kind === "import") return {kind: "import", run_id: s.run_id};
    // A gallery "view" always carries default filters (sort, hides...), so it usually means the whole library.
    // Astro works on folders: opened by hand, the user picks the folder in step 1.
    if (s.kind === "view") return null;
    if (s.kind === "selection") {
      const paths = ctx.selection.length ? ctx.selection : (ctx.photo ? [ctx.photo] : []);
      return paths.length ? {kind: "selection", paths: paths.slice(0, MAX_SELECTION)} : null;
    }
    return null;
  }

  /* Same photo set? (context is re-sent on every change; only a new scope reloads step 1) */
  function scopeKey(req) {
    if (!req) return "";
    if (req.kind === "import") return "import:" + req.run_id;
    if (req.kind === "view") return "view:" + (typeof req.query === "string" ? req.query : JSON.stringify(req.query));
    return "selection:" + req.paths.join("\n");
  }

  /* The folder of a Facet photo path, as Facet stores it (its own separator kept), ending in a separator so
   * "astro" never also matches "astro-annotated". {prefix, name} or null. */
  function folderOfPath(p) {
    if (typeof p !== "string" || !p) return null;
    const i = Math.max(p.lastIndexOf("/"), p.lastIndexOf("\\"));
    if (i <= 0) return null;
    const dir = p.slice(0, i);
    const name = dir.split(/[\\/]/).filter(Boolean).pop() || dir;
    return {prefix: dir + p.charAt(i), name: name};
  }

  /* What Facet is showing, as a thing the panel can load with one click (the top "Load ..." button), or null.
   * Order: photos ticked in the Gallery > the album being viewed (/album/<id>) > the open photo's folder
   * (/photo?path=) > the import the panel was opened from > the folder filter the panel was opened on.
   * The live context carries the route, the album id and the open photo, not the folder being browsed: Facet strips
   * the query (?path_prefix=, ?prefix=) from `route`, so a browsed folder is known only from the open photo's path or
   * from the scope the panel was opened with. */
  /* The album id of a context: its album_id, else an /album/<id> route (also with an auxiliary outlet such as
   * "/album/42(aux:photo)", which Facet's own albumIdOf does not read). */
  function albumOf(ctx) {
    if (!ctx) return null;
    if (ctx.album_id != null && /^\d+$/.test(String(ctx.album_id))) return Number(ctx.album_id);
    const m = /^\/album\/(\d+)(?:[\/(]|$)/.exec(typeof ctx.route === "string" ? ctx.route : "");
    return m ? Number(m[1]) : null;
  }

  /* lastAlbumId: the album the user viewed last. A photo opened from an album arrives as /photo?path= with no
   * album (Facet does not pass it), so the panel offers that album for the photo (setups are kept per album) once
   * it has checked the photo is in it; the returned target then carries `photo` and `folder` for that check and
   * for the fallback. */
  function facetTarget(ctx, lastAlbumId) {
    if (!ctx) return null;
    const s = ctx.scope || {};
    if (s.kind === "selection" && ctx.selection && ctx.selection.length) {
      return {kind: "selection", key: "selection:" + ctx.selection.join("\n"), paths: ctx.selection.slice(0, MAX_SELECTION)};
    }
    const aid = albumOf(ctx);
    if (aid != null) return {kind: "album", key: "album:" + aid, album_id: aid};
    const f = folderOfPath(ctx.photo);
    if (f && lastAlbumId != null && /^\d+$/.test(String(lastAlbumId))) {
      return {kind: "album", key: "album:" + Number(lastAlbumId), album_id: Number(lastAlbumId), photo: ctx.photo,
              folder: {kind: "folder", key: "folder:" + f.prefix, prefix: f.prefix, name: f.name}};
    }
    if (f) return {kind: "folder", key: "folder:" + f.prefix, prefix: f.prefix, name: f.name};
    if (s.kind === "import") return {kind: "import", key: "import:" + s.run_id, run_id: s.run_id};
    let pre = s.path_prefix || null;
    if (!pre && s.kind === "view" && typeof s.query === "string") {
      try { pre = new URLSearchParams(s.query.replace(/^\?/, "")).get("path_prefix"); } catch (e) { pre = null; }
    } else if (!pre && s.kind === "view" && s.query && typeof s.query === "object" && typeof s.query.path_prefix === "string") {
      pre = s.query.path_prefix;
    }
    if (pre) {
      const sep = pre.indexOf("\\") >= 0 ? "\\" : "/";
      const p = /[\\/]$/.test(pre) ? pre : pre + sep;
      const name = p.split(/[\\/]/).filter(Boolean).pop() || p;
      return {kind: "folder", key: "folder:" + p, prefix: p, name: name};
    }
    return null;
  }

  /* The album the panel may offer for a photo opened from an album: the last album seen in a context. Facet passes
   * no album with a photo, so the memory is only valid while the user stays in the album/photo part of Facet: a
   * context with neither an album nor a photo (Albums list, Add-ons page, Gallery) means they left, so forget it. */
  function nextLastAlbum(ctx, last) {
    const aid = albumOf(ctx);
    if (aid != null) return aid;
    if (ctx && ctx.photo) return last == null ? null : last;
    return null;
  }

  /* The panel's top status, from what Facet shows (a facetTarget or null) and the key of what is loaded ("" = nothing):
   *   nothing  - nothing loaded, Facet shows something loadable  -> "Nothing loaded yet." + Load button
   *   empty    - nothing loaded, Facet shows nothing loadable    -> "Open an album, a folder or a photo..."
   *   current  - the loaded set IS what Facet shows              -> "Loaded: ... (check)"
   *   other    - loaded, Facet shows another loadable thing      -> "Loaded: ..." + "Facet is showing: ..." + Load instead
   *   away     - loaded, Facet shows nothing loadable            -> "Loaded: ..." + the open/pick hint */
  function loadState(target, loadedKey) {
    if (!loadedKey) return target ? "nothing" : "empty";
    if (!target) return "away";
    return target.key === loadedKey ? "current" : "other";
  }

  /* The set the add-on already holds (api/loaded .loaded: key, label, album, via "photos"|"scope", body), as the
   * page's own load variables, so a panel opened, reloaded or restarted later starts at "Loaded: <label>" (B-P9).
   * lastAlbumId: a held album is also "the album viewed last", so a photo of it opened next is that album. Null when
   * nothing usable is held. */
  function restoredLoad(meta) {
    if (!meta || typeof meta !== "object" || typeof meta.key !== "string" || !meta.key) return null;
    // A placeholder name ("Album #6", from an older build that sent one before the album list arrived) is not kept.
    let label = typeof meta.label === "string" ? meta.label : "";
    if (/^Album #\d+$/.test(label)) label = UNNAMED_ALBUM;
    // Only the placeholder form "#<id>" of that album is dropped: a real name ("2024") stays.
    const a = meta.album && /^\d+$/.test(String(meta.album.id))
      ? {id: Number(meta.album.id), name: String(meta.album.name || "") === "#" + String(meta.album.id) ? "" : String(meta.album.name || "")} : null;
    const body = meta.body && typeof meta.body === "object" ? meta.body : {};
    const out = {loadedKey: meta.key, loadedLabel: label, loadedAlbum: a, lastManual: null, scopeReq: null,
                 lastAlbumId: a ? a.id : null};
    if (meta.via === "scope") out.scopeReq = body;
    else out.lastManual = [body, label, a, meta.key];
    return out;
  }

  /* A held album load whose name was a placeholder gets its real name once the album list is known. ``held``:
   * {label, album, key, body}; returns [body, label, album, key] with the name filled in, or null while it is
   * still unknown (the caller must not send a placeholder label). A named or non-album load comes back as is. */
  function healLoad(held, albums) {
    const a = held.album;
    if (!a) return [held.body, held.label, a, held.key];
    const nm = a.name && a.name !== "" ? a.name : albumWhat(albums, a.id, null);
    if (!nm) return null;
    return [held.body, "Album " + nm, {id: a.id, name: nm}, held.key];
  }

  /* annotation_view (PLUGIN_BOUNDARY.md §6c): how Facet draws this add-on's sky labels. Only the contract's keys,
   * with the right types, go out; `visible` defaults to false (labels start hidden). */
  const KEY_RE = /^[A-Za-z0-9_.-]{1,40}$/;
  function num(x) { return typeof x === "number" && isFinite(x); }
  function sanitizeView(v) {
    v = v && typeof v === "object" ? v : {};
    const out = {visible: v.visible === true};
    if (v.groups && typeof v.groups === "object") {
      const g = {};
      Object.keys(v.groups).slice(0, 20).forEach(function (k) {
        if (KEY_RE.test(k) && typeof v.groups[k] === "boolean") g[k] = v.groups[k];
      });
      out.groups = g;
    }
    if (v.score === null || num(v.score)) out.score = v.score;
    if (v.metrics && typeof v.metrics === "object") {
      const m = {};
      Object.keys(v.metrics).slice(0, 10).forEach(function (k) { if (KEY_RE.test(k) && num(v.metrics[k])) m[k] = v.metrics[k]; });
      out.metrics = m;
    }
    if (typeof v.show_scores === "boolean") out.show_scores = v.show_scores;
    if (typeof v.show_members === "boolean") out.show_members = v.show_members;
    if (num(v.star_mag) && v.star_mag >= -2 && v.star_mag <= 6.5) out.star_mag = v.star_mag;
    return out;
  }

  /* opts: {win, parent, nonce, onContext(ctx)}. Without a nonce (standalone page) the bridge stays inert. */
  function createBridge(opts) {
    const win = opts.win, parent = opts.parent, nonce = opts.nonce;
    const active = !!(nonce && parent && parent !== win);
    let ctx = null;

    function post(msg) {
      if (!active) return false;
      const m = Object.assign({}, msg, {v: V, nonce: nonce});
      parent.postMessage(m, "*");   // an opaque origin cannot name the host's origin (spec §8)
      return true;
    }

    function onMessage(ev) {
      if (!active || !ev || ev.source !== parent) return false;
      const d = ev.data;
      if (!d || typeof d !== "object" || d.v !== V || (d.type !== "context" && d.type !== "theme")) return false;
      if (!constEq(d.nonce, nonce)) return false;
      if (d.type === "theme") {
        const t = themeOf(d.theme);
        if (!t) return false;
        if (ctx) ctx.theme = t;
        if (opts.onTheme) opts.onTheme(t);
        return true;
      }
      ctx = sanitizeContext(d);
      if (ctx.theme && opts.onTheme) opts.onTheme(ctx.theme);   // before the context, so the first paint is right
      if (opts.onContext) opts.onContext(ctx);
      return true;
    }

    if (active && win && win.addEventListener) win.addEventListener("message", onMessage);

    return {
      active: active,
      handle: onMessage,
      context: function () { return ctx; },
      ready: function () { return post({type: "ready"}); },
      showPhotos: function (paths) { return post({type: "show_photos", paths: strList(paths, MAX_SELECTION)}); },
      openPhoto: function (path) { return typeof path === "string" && path ? post({type: "open_photo", path: path}) : false; },
      refresh: function (paths) { return post({type: "refresh", paths: strList(paths, 5000)}); },
      openMap: function (site) {
        return Object.prototype.hasOwnProperty.call(MAP_SITES, site) ? post({type: "open_map", site: site}) : false;
      },
      annotationView: function (view) { return post({type: "annotation_view", view: sanitizeView(view)}); },
      close: function () { return post({type: "close"}); },
    };
  }

  /* Facet or the add-on restarted under an open panel: with the add-on gone, Facet answers the CORS preflight 404
     and fetch rejects with a bare "Failed to fetch"; once it is back, this panel's nonce is stale (403). Either
     way the panel is dead and a running solve (held in the add-on's memory) is lost: say so, in plain words. */
  const STALE = "astro-id is not answering: Facet or the add-on restarted, so this panel is out of date and a " +
                "running solve was lost. Close and reopen the Astro panel, then solve again.";

  const HICCUP = "Astro did not answer just now (network hiccup). Trying again.";

  /* Two versions of the "YYYY-MM-DD.n" form (a missing part counts as 0): -1, 0 or 1. */
  function compareVersions(a, b) {
    const parts = function (v) {
      const m = /^(\d{4})-(\d{2})-(\d{2})(?:\.(\d+))?$/.exec(String(v || ""));
      return m ? [+m[1], +m[2], +m[3], +(m[4] || 0)] : null;
    };
    const x = parts(a), y = parts(b);
    if (!x || !y) return 0;
    for (let i = 0; i < 4; i++) if (x[i] !== y[i]) return x[i] < y[i] ? -1 : 1;
    return 0;
  }

  /* Self-update (serve.py api/restart, keeper.py). Words the panel shows: */
  const UPDATE_NOTE = "Updating Astro…";
  const UPDATE_MANUAL = "Astro needs one restart to update: on Facet's Add-ons page click Stop, then Open.";
  const UPDATE_REOPEN = "Astro was updated: close and reopen the Astro panel.";
  const UPDATE_WAIT = {solve: "Astro will update after this solve.", export: "Astro will update after this export.",
                       save: "Astro will update after this save.", undo: "Astro will update after this undo.",
                       unsaved: "Astro will update after you save these results to Facet."};
  // B-P10: the new code on disk did not start in its trial run; the running add-on keeps the previous version
  const UPDATE_FAILED = "An update to Astro is not ready yet; still running the previous version.";
  // the new version passed its trial run but stopped right after the switch: the keeper answers on its own
  const UPDATE_BROKEN = "An update to Astro did not start; Astro will try again as soon as its files change.";
  // the add-on did not answer at all after an update (an add-on without the safe-update keeper)
  // Standalone (astro-id serve): the server is a program on this computer, not a Facet add-on (finding D01).
  // #30: while it is down the page keeps asking and picks the restarted server up by itself (markDown / clearDown)
  const STALE_LOCAL = "astro-id is not answering: it was stopped or closed. Start astro-id serve again; this page picks it up by itself.";
  // ...unless the page itself gave up (markStale: a self-update that did not come back): then it is locked
  const STALE_LOCKED_LOCAL = "astro-id is not answering: it was stopped or closed. Start astro-id serve again, then refresh this page.";
  const UPDATE_LOST = "Astro did not come back after updating: on Facet's Add-ons page click Stop, then Open.";
  // the small print after a "manual" message
  const UPDATE_NOTES = {newer_addon: "the add-on has newer code than this panel",
                        newer_panel: "this panel is newer than the running add-on",
                        not_picked: "the add-on did not pick up the new code"};

  /* What the panel does about the running add-on's code, from api/state (`st`), this page's version and what it
   * already tried ({restarts: n, reloaded: bool}). {action, message?, busy?}:
   *   none    - same code
   *   restart - the add-on's code changed on disk (and passed its trial run), or this page is newer: POST
   *             api/restart, wait for a new boot
   *   wait    - same, but a solve / export runs: say so, ask again when it ends
   *   pending - new code on disk is settling or being tried: nothing shown, ask again in a few seconds
   *   failed  - the new code did not start: one calm line (message), keep working, ask again now and then
   *   reload  - the add-on is newer than this page: reload the page (once)
   *   manual  - it cannot be done automatically: one sentence (an add-on too old to restart itself, or a restart /
   *             reload that did not help) */
  function updatePlan(st, pageVersion, tried) {
    st = st || {}; tried = tried || {};
    const u = st.update && typeof st.update === "object" ? st.update : null;
    const differs = st.page_version !== pageVersion;
    const changed = !!(u && u.supported && u.code_changed);
    const serverNewer = differs && !changed && compareVersions(st.page_version, pageVersion) > 0;
    if (u && u.supported && u.fallback) return {action: "failed", message: UPDATE_BROKEN, fallback: true};
    // the running add-on is newer than this page: reload first (it says the rest once reloaded)
    if (u && u.supported && u.update_failed && !serverNewer) return {action: "failed", message: UPDATE_FAILED};
    if (u && u.supported && u.pending && !changed && !serverNewer) return {action: "pending"};
    if (!differs && !changed) return {action: "none"};
    if (!changed && compareVersions(st.page_version, pageVersion) > 0) {
      return tried.reloaded ? {action: "manual", message: UPDATE_REOPEN, note: UPDATE_NOTES.newer_addon}
                            : {action: "reload"};
    }
    if (!u || !u.supported) {
      return differs ? {action: "manual", message: UPDATE_MANUAL, note: UPDATE_NOTES.newer_panel}
                     : {action: "none"};
    }
    if (!changed || (tried.restarts || 0) >= 2) {   // a restart that did not bring the same code: stop trying
      return differs ? {action: "manual", message: UPDATE_MANUAL, note: UPDATE_NOTES.not_picked}
                     : {action: "none"};
    }
    if (u.busy) return {action: "wait", busy: u.busy, message: UPDATE_WAIT[u.busy] || UPDATE_WAIT.solve};
    // This page is older than the code on disk too, so it reloads after the restart, and a reloaded page does not
    // show the last solve's results: ask for Save to Facet first rather than hide them.
    if (u.unsaved && u.disk_page_version && u.disk_page_version !== pageVersion) {
      return {action: "wait", busy: "unsaved", message: UPDATE_WAIT.unsaved};
    }
    return {action: "restart"};
  }

  /* api/restart said no ({restart: false, reason, busy?}): what to show. */
  function restartRefused(r) {
    if (r.reason === "busy") return {action: "wait", busy: r.busy, message: UPDATE_WAIT[r.busy] || UPDATE_WAIT.solve};
    if (r.reason === "unsaved") return {action: "wait", busy: "unsaved", message: UPDATE_WAIT.unsaved};
    if (r.reason === "unsupported") return {action: "manual", message: UPDATE_MANUAL, note: ""};
    if (r.reason === "update_failed") return {action: "failed", message: UPDATE_FAILED};
    if (r.reason === "pending") return {action: "pending"};
    return {action: "none"};   // current: nothing to update after all
  }

  /* After api/restart: ask api/state until it answers from a new process (update.boot differs). Requests made while
   * the add-on restarts wait in its listen queue or fail; both just mean "again". The new state, or null after
   * opts.timeoutMs. opts.sleep (tests) replaces setTimeout. */
  async function waitForBoot(getState, oldBoot, opts) {
    opts = opts || {};
    const sleep = opts.sleep || function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
    const now = opts.now || function () { return Date.now(); };
    const end = now() + (opts.timeoutMs || 45000);
    for (;;) {
      await sleep(opts.delayMs || 600);
      try {
        const st = await getState();
        if (st && st.update && st.update.boot && st.update.boot !== oldBoot) return st;
      } catch (e) { /* restarting */ }
      if (now() >= end) return null;
    }
  }

  /* The page's own URL with astro_reloaded=1 (the nonce stays: Facet's proxy accepts it on the document request). */
  function reloadUrl(href) {
    const u = String(href || "");
    if (/[?&]astro_reloaded=1(&|#|$)/.test(u)) return u;
    const i = u.indexOf("#"), base = i >= 0 ? u.slice(0, i) : u, hash = i >= 0 ? u.slice(i) : "";
    return base + (base.indexOf("?") >= 0 ? "&" : "?") + "astro_reloaded=1" + hash;
  }

  /* A poll loop that never overlaps itself: the next call is scheduled only after the previous one finished
   * (setTimeout chain, not setInterval). fn returns false to stop the loop. timers: {set, clear} (tests). */
  function makePoller(fn, ms, timers) {
    const T = timers || {set: function (f, d) { return setTimeout(f, d); }, clear: function (t) { clearTimeout(t); }};
    let running = false, handle = null;
    async function tick() {
      handle = null;
      if (!running) return;
      let again = true;
      try { again = (await fn()) !== false; } catch (e) { again = true; }
      if (running && again) handle = T.set(tick, ms); else running = false;
    }
    return {
      start: function () { if (running) return false; running = true; handle = T.set(tick, ms); return true; },
      stop: function () { running = false; if (handle !== null) T.clear(handle); handle = null; },
      get running() { return running; },
    };
  }

  /* fetch wrapper: relative URLs only, X-Addon-Nonce on every request, JSON in and out. Credentials: none in the
   * add-on (the nonce is the key; Facet's own cookies never go to the add-on); the standalone page (no nonce) sends
   * its own same-origin access cookie. */
  function makeApi(fetchFn, nonce, tab) {
    const cred = nonce ? "omit" : "same-origin";
    function headers(extra) {
      const h = Object.assign({}, extra || {});
      if (nonce) h["X-Addon-Nonce"] = nonce;
      else if (tab) h["X-Astro-Tab"] = tab;   // standalone: which tab asks (one tab holds astro-id, R2-02)
      return h;
    }
    // A fetch that rejects once is a hiccup (e.transient: poll again); two in a row, or a stale nonce, means the
    // add-on or Facet restarted (e.stale: the panel is dead).
    let fails = 0;
    async function send(path, opt) {
      if (/^[a-z]+:|^\/\//i.test(path) || path.charAt(0) === "/") throw new Error("relative URLs only");
      try { const r = await fetchFn(path, opt); fails = 0; return r; }
      catch (e) {
        // B-P30: a request the page cancelled (a stale thumbnail on a folder switch) is no sign of a stopped server
        if (opt && opt.signal && opt.signal.aborted) { const a = new Error("aborted"); a.aborted = true; throw a; }
        fails += 1;
        const err = new Error(fails >= 2 ? STALE : HICCUP);
        if (fails >= 2) err.stale = true; else err.transient = true;
        throw err;
      }
    }
    // Facet's own refusals carry {"detail": ...}; the add-on's carry {"error": ...}.
    function stale(r, doc) { return r.status === 403 && /stale panel nonce/i.test((doc && (doc.detail || doc.error)) || ""); }
    async function call(path, body) {
      const opt = body === undefined
        ? {method: "GET", headers: headers(), credentials: cred}
        : {method: "POST", headers: headers({"Content-Type": "application/json"}), body: JSON.stringify(body),
           credentials: cred};
      const r = await send(path, opt);
      const doc = await r.json().catch(function () { return {error: "HTTP " + r.status}; });
      if (!r.ok) {
        const err = new Error(stale(r, doc) ? STALE : (doc.error || doc.detail || ("HTTP " + r.status)));
        if (stale(r, doc)) err.stale = true;
        if (doc && doc.tab === true) err.tab = true;
        throw err;
      }
      return doc;
    }
    async function blob(path, signal) {   // signal: an AbortSignal (B-P30), optional
      const r = await send(path, Object.assign({method: "GET", headers: headers(), credentials: cred}, signal ? {signal: signal} : {}));
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.blob();
    }
    // A POST sent as the page closes (keepalive outlives the page); nothing waits for it and a failure is ignored.
    // It bypasses send(): a request cut off by the closing page must not count as a failed fetch, or a page that
    // stays (back/forward cache) starts one step closer to "astro-id is not answering".
    function bye(path, body) {
      if (/^[a-z]+:|^\/\//i.test(path) || path.charAt(0) === "/") return;
      try {
        Promise.resolve(fetchFn(path, {method: "POST", keepalive: true, headers: headers({"Content-Type": "application/json"}),
                                       body: JSON.stringify(body), credentials: cred})).catch(function () {});
      } catch (e) { /* the page is closing */ }
    }
    return {call: call, blob: blob, bye: bye};
  }

  // The header badge, one plain thing to quote: "astro-id 0.3.0 (2026-12-05)" (Ray, 2026-12-05). The branch and
  // commit are in Help (buildLabel), not in the badge.
  // The version id (owner 2026-12-06, all projects): name-X.Y.Z-sha, e.g. "astro-id-0.4.0-f13e5cb" ("+" after the
  // sha = uncommitted code); no sha outside a git checkout. The release date is in the badge's tooltip.
  function versionLabel(build) {
    if (!build || typeof build.version !== "string" || !build.version) return "";
    const c = typeof build.commit === "string" && /^[0-9a-f]{4,40}\+?$/.test(build.commit) ? "-" + build.commit : "";
    return "astro-id-" + build.version + c;
  }
  // Help's build line for maintainers: "0.3.0 · standalone-round2@abc1234" ("+" = uncommitted code).
  function buildLabel(build) {
    if (!build || typeof build.version !== "string" || !build.version) return "";
    let s = build.version;
    if (typeof build.commit === "string" && build.commit) {
      s += " · " + (typeof build.branch === "string" && build.branch && build.branch !== "HEAD" ? build.branch + "@" : "") + build.commit;
    }
    return s;
  }

  /** Clock offset from what the camera shows now: offset = true time - camera time, to the minute, written like
   *  timeutil.format_offset ("+2559d11h08m", "-1h05m", "+00m"). `trueMs` and the camera text are both local wall time
   *  ("YYYY-MM-DD HH:MM[:SS]" or the datetime-local "YYYY-MM-DDTHH:MM"). null when the camera text cannot be read. */
  function offsetFromClocks(trueMs, cameraText) {
    const m = /^\s*(\d{4})-(\d{1,2})-(\d{1,2})[T ](\d{1,2}):(\d{2})(?::(\d{2}))?\s*$/.exec(String(cameraText || ""));
    if (!m || typeof trueMs !== "number" || !isFinite(trueMs)) return null;
    const cam = new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +(m[6] || 0)).getTime();
    if (!isFinite(cam)) return null;
    return formatOffsetMin(Math.round((trueMs - cam) / 60000));
  }

  /** Whole minutes as timeutil.format_offset writes them: 0 = "+00m", 90 = "+1h30m", -3 = "-03m". */
  function formatOffsetMin(mins) {
    const total = Math.abs(Math.round(mins)), d = Math.floor(total / 1440), h = Math.floor((total % 1440) / 60), mm = total % 60;
    return (mins < 0 && total ? "-" : "+") + (d ? d + "d" : "") + (h || d ? h + "h" : "") + String(mm).padStart(2, "0") + "m";
  }

  /** Step 2 time table (owner 2026-12-16): a camera or typed wall time ("YYYY:MM:DD HH:MM[:SS]" as EXIF writes it,
   *  "YYYY-MM-DD[T ]HH:MM[:SS]", a zone suffix ignored) in whole minutes on a timezone-free scale (seconds dropped),
   *  so camera + offset is plain addition as in the engine (the offset is added before the timezone). null when
   *  unreadable. */
  function cameraMinutes(text) {
    const m = /^\s*(\d{4})[:-](\d{1,2})[:-](\d{1,2})[T ](\d{1,2}):(\d{2})/.exec(String(text == null ? "" : text));
    if (!m) return null;
    const ms = Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]);
    return isFinite(ms) ? Math.round(ms / 60000) : null;
  }
  /** Minutes from cameraMinutes back to the datetime-local text "YYYY-MM-DDTHH:MM". */
  function wallText(mins) {
    if (typeof mins !== "number" || !isFinite(mins)) return "";
    const d = new Date(Math.round(mins) * 60000), p = function (x) { return String(x).padStart(2, "0"); };
    return d.getUTCFullYear() + "-" + p(d.getUTCMonth() + 1) + "-" + p(d.getUTCDate()) + "T" + p(d.getUTCHours()) + ":" + p(d.getUTCMinutes());
  }
  /** The offset that makes the camera time read as the typed real time ("" when the real time is empty: the camera
   *  was right); null when either cannot be read. */
  function offsetFromReal(cameraText, realText) {
    if (!String(realText == null ? "" : realText).trim()) return "";
    const c = cameraMinutes(cameraText), r = cameraMinutes(realText);
    return c === null || r === null ? null : formatOffsetMin(r - c);
  }
  /** The real time (datetime-local text) the camera time plus the offset gives; null when either cannot be read. */
  function realFromOffset(cameraText, offsetText) {
    const c = cameraMinutes(cameraText), o = offsetMinutes(offsetText);
    return c === null || o === null ? null : wallText(c + Math.round(o));
  }

  /** True when a saved clock offset means "the camera clock was right": empty, or a zero such as "+00m", "-0h00m",
   *  "+0d0h0m0s". Anything else (or text that is not an offset) is false. */
  function zeroOffset(text) {
    return offsetMinutes(text) === 0;   // any spelling parse_offset reads as no shift
  }

  /** A clock offset as timeutil.parse_offset reads it ("+2559d11h08m", "-1h30m", "90m", "2559d 11:08", "-00:30",
   *  "0"), in minutes; null when the text is not an offset. Empty = 0. */
  function offsetMinutes(text) {
    const s = String(text == null ? "" : text).trim();
    if (!s || /^[+-]?0+$/.test(s)) return 0;
    let m = /^([+-])?\s*(?:(\d+)\s*d\s*)?(\d+):(\d{2})(?::(\d{2}))?$/.exec(s);
    if (m) { const v = (+m[2] || 0) * 1440 + +m[3] * 60 + +m[4] + (+m[5] || 0) / 60; return m[1] === "-" ? -v : v; }
    m = /^([+-])?\s*(?:(\d+(?:\.\d+)?)\s*d)?\s*(?:(\d+(?:\.\d+)?)\s*h)?\s*(?:(\d+(?:\.\d+)?)\s*m(?:in)?)?\s*(?:(\d+(?:\.\d+)?)\s*s)?$/i.exec(s);
    if (!m || !(m[2] || m[3] || m[4] || m[5])) return null;
    const v = (+m[2] || 0) * 1440 + (+m[3] || 0) * 60 + (+m[4] || 0) + (+m[5] || 0) / 60;
    return m[1] === "-" ? -v : v;
  }

  /** Viewer and F5 (standalone): the photo the viewer shows lives in the URL hash ("#photo=<encoded path>"), so a
   *  reload opens the same photo again. ``photoFromHash`` reads it (null when absent or unreadable); ``photoHash``
   *  writes it ("" clears it). */
  function photoFromHash(hash) {
    const m = /(?:^#|&)photo=([^&]*)/.exec(String(hash || ""));
    if (!m) return null;
    try { return decodeURIComponent(m[1]) || null; } catch (e) { return null; }
  }
  /* #19 (R2-14 rest): a camera RAW file by its extension, the same list as the engine's RAW_EXT (astro_id/imageio.py;
     a test in tests/js/panel-local.test.js keeps them equal). A folder of RAW files only is solved from RAW whatever "Solve from" says. */
  const RAW_FILE = /\.(arw|cr2|cr3|nef|dng|orf|rw2|raf|pef|srw|nrw|3fr|iiq)$/i;
  function isRawFile(path) { return RAW_FILE.test(String(path || "")); }
  function folderFromHash(hash) {
    const m = /(?:^#|&)folder=([^&]*)/.exec(String(hash || ""));
    if (!m) return null;
    try { return decodeURIComponent(m[1]) || null; } catch (e) { return null; }
  }
  // Standalone F5 memory: "#folder=<path>&photo=<path>"; the folder survives a server restart (n-lifecycle)
  function photoHash(path, folder) {
    const parts = [];
    if (folder) parts.push("folder=" + encodeURIComponent(folder));
    if (path) parts.push("photo=" + encodeURIComponent(path));
    return parts.length ? "#" + parts.join("&") : "";
  }

  /** One position from the photos' own GPS ([lat, lon] or [lat, lon, elev] each, others skipped): the median of each
   *  part, so one stray fix does not move it. {lat, lon, elev (null when none had it), count}, or null. */
  function medianGps(list) {
    const pts = (Array.isArray(list) ? list : []).filter(function (g) {
      return Array.isArray(g) && g.length >= 2 && num(g[0]) && num(g[1]) && Math.abs(g[0]) <= 90 && Math.abs(g[1]) <= 180;
    });
    if (!pts.length) return null;
    const med = function (xs) {
      const s = xs.slice().sort(function (a, b) { return a - b; }), h = Math.floor(s.length / 2);
      return s.length % 2 ? s[h] : (s[h - 1] + s[h]) / 2;
    };
    const el = pts.map(function (g) { return g[2]; }).filter(num);
    return {lat: med(pts.map(function (g) { return g[0]; })), lon: med(pts.map(function (g) { return g[1]; })),
            elev: el.length ? med(el) : null, count: pts.length};
  }

  /** 0.12.19 (owner 2026-12-18: "different dates and times, and same offset"): what a folder mixes. A clock offset
   *  fits one camera clock on one outing. ``cameras``: the camera names of the photos that have a camera time, most
   *  photos first ([{name, n}], ties by name); ``nights``: how many nights those times fall on (a time before noon
   *  counts with the evening before, so one night past midnight is one night). Rows: the photo list ({camera,
   *  date_taken, date_manually_set}). */
  function folderMix(rows) {
    const cams = {}, nights = {};
    (Array.isArray(rows) ? rows : []).forEach(function (p) {
      if (!p || p.date_manually_set) return;
      const m = cameraMinutes(p.date_taken);
      if (m === null) return;
      if (!p.edit_time) nights[new Date((m - 720) * 60000).toISOString().slice(0, 10)] = 1;
      const c = typeof p.camera === "string" ? p.camera.trim() : "";
      if (c) cams[c] = (cams[c] || 0) + 1;
    });
    const cameras = Object.keys(cams).map(function (k) { return {name: k, n: cams[k]}; })
      .sort(function (a, b) { return b.n - a.n || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0); });
    return {cameras: cameras, nights: Object.keys(nights).length};
  }

  return {V: V, MAP_SITES: MAP_SITES, folderMix: folderMix, readNonce: readNonce, offsetFromClocks: offsetFromClocks, formatOffsetMin: formatOffsetMin, cameraMinutes: cameraMinutes, wallText: wallText, offsetFromReal: offsetFromReal, realFromOffset: realFromOffset, zeroOffset: zeroOffset, offsetMinutes: offsetMinutes, photoFromHash: photoFromHash, folderFromHash: folderFromHash, isRawFile: isRawFile, photoHash: photoHash, medianGps: medianGps, constEq: constEq, sanitizeContext: sanitizeContext, themeOf: themeOf, localeOf: localeOf, albumWhat: albumWhat, healLoad: healLoad, UNNAMED_ALBUM: UNNAMED_ALBUM,
          scopeRequest: scopeRequest, scopeKey: scopeKey, createBridge: createBridge, makeApi: makeApi,
          sanitizeView: sanitizeView, compareVersions: compareVersions, makePoller: makePoller, STALE: STALE, STALE_LOCAL: STALE_LOCAL, STALE_LOCKED_LOCAL: STALE_LOCKED_LOCAL, HICCUP: HICCUP, folderOfPath: folderOfPath, facetTarget: facetTarget, albumOf: albumOf,
          nextLastAlbum: nextLastAlbum, loadState: loadState, restoredLoad: restoredLoad, updatePlan: updatePlan, restartRefused: restartRefused,
          waitForBoot: waitForBoot, reloadUrl: reloadUrl, UPDATE_NOTE: UPDATE_NOTE, UPDATE_NOTES: UPDATE_NOTES, UPDATE_MANUAL: UPDATE_MANUAL,
          UPDATE_REOPEN: UPDATE_REOPEN, UPDATE_WAIT: UPDATE_WAIT, UPDATE_FAILED: UPDATE_FAILED,
          UPDATE_BROKEN: UPDATE_BROKEN, UPDATE_LOST: UPDATE_LOST, versionLabel: versionLabel, buildLabel: buildLabel};
});
