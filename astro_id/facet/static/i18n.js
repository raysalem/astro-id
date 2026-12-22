/* astro-id panel words: language bundles, t() and the language choice. Plain ES2017, no build step.
 *
 * Bundles are flat JSON objects, one per language (static/i18n/<code>.json), inlined into the page by serve.py
 * (window.ASTRO_I18N_BUNDLES): the add-on panel is an opaque-origin sandbox with no static route, so nothing is
 * fetched. A value is a string with {name} placeholders, or a plural {"one": "...", "other": "..."} counted by {n}
 * (the form comes from Intl.PluralRules; ja, ko and zh need only "other"). A key missing in a language falls back to
 * English, and to the key itself when English lacks it too (tests/js/i18n.test.js prevents that).
 *
 * The page inlines this file; Node's test runner loads it with require().
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.AstroI18n = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /* Same codes, names and order as Facet's i18n LANGUAGES, plus Japanese and Korean. */
  const LANGUAGES = [
    {code: "en", name: "English"}, {code: "fr", name: "Français"}, {code: "de", name: "Deutsch"},
    {code: "it", name: "Italiano"}, {code: "es", name: "Español"}, {code: "pt", name: "Português"},
    {code: "zh", name: "简体中文"}, {code: "ja", name: "日本語"}, {code: "ko", name: "한국어"},
  ];
  const CODES = LANGUAGES.map(function (l) { return l.code; });
  // English text that reaches the page from elsewhere (bridge.js constants, stored load labels, server errors):
  // tx() finds it under these key prefixes and shows it in the current language.
  const FROM_ENGLISH = ["bridge.", "label.", "server."];
  const STORE_KEY = "astro-id.lang";

  /* A BCP 47 tag ("fr-CA", "zh-Hant-TW", "pt_BR") -> a supported code, or null. Every zh-* is simplified Chinese. */
  function supported(tag) {
    if (typeof tag !== "string" || !tag) return null;
    const p = tag.trim().toLowerCase().replace("_", "-").split("-")[0];
    return CODES.indexOf(p) >= 0 ? p : null;
  }

  /* The language to show: the user's choice, else Facet's locale (panel), else the browser's list, else English.
   * Only codes that have a bundle count. */
  function pick(opts) {
    opts = opts || {};
    const have = opts.available || CODES;
    const ok = function (t) { const c = supported(t); return c && have.indexOf(c) >= 0 ? c : null; };
    const tries = [opts.choice, opts.locale].concat(Array.isArray(opts.browser) ? opts.browser : []);
    for (let i = 0; i < tries.length; i++) { const c = ok(tries[i]); if (c) return c; }
    return "en";
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
    });
  }
  function raw(html) { return {__html: String(html == null ? "" : html)}; }
  function fill(s, vars, html) {
    return s.replace(/\{([A-Za-z0-9_]+)\}/g, function (m, k) {
      if (!vars || !Object.prototype.hasOwnProperty.call(vars, k)) return m;
      const v = vars[k];
      if (v && typeof v === "object" && "__html" in v) return html ? v.__html : v.__html.replace(/<[^>]*>/g, "");
      return html ? esc(v) : String(v == null ? "" : v);
    });
  }
  function escRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }

  /* create(bundles, lang): the words of one page. */
  function create(bundles, lang) {
    bundles = bundles && typeof bundles === "object" ? bundles : {};
    const en = bundles.en || {};
    let cur = "en", words = en, rules = null;
    const available = CODES.filter(function (c) { return c === "en" || (bundles[c] && typeof bundles[c] === "object"); });

    function setLang(code) {
      cur = available.indexOf(code) >= 0 ? code : "en";
      words = bundles[cur] || en;
      try { rules = new Intl.PluralRules(cur); } catch (e) { rules = null; }
      return cur;
    }
    function entry(key) {
      const v = Object.prototype.hasOwnProperty.call(words, key) ? words[key] : undefined;
      if (v != null) return v;
      return Object.prototype.hasOwnProperty.call(en, key) ? en[key] : undefined;
    }
    function form(v, vars) {
      if (typeof v === "string") return v;
      if (!v || typeof v !== "object") return null;
      const n = vars && typeof vars.n === "number" ? vars.n : NaN;
      let cat = "other";
      if (rules && isFinite(n)) { try { cat = rules.select(n); } catch (e) { cat = "other"; } }
      else if (n === 1) cat = "one";
      return v[cat] != null ? v[cat] : v.other != null ? v.other : v.one != null ? v.one : null;
    }
    /* t(key, vars): plain text (escape it before innerHTML). */
    function t(key, vars) { const s = form(entry(key), vars); return s == null ? key : fill(s, vars, false); }
    /* th(key, vars): HTML. The template's own markup is kept; every value is escaped unless given as raw(html). */
    function th(key, vars) { const s = form(entry(key), vars); return s == null ? esc(key) : fill(s, vars, true); }

    // English -> key, for tx(): exact texts first, then templates with placeholders (longest first).
    let exact = null, patterns = null;
    function index() {
      exact = new Map(); patterns = [];
      Object.keys(en).forEach(function (k) {
        if (!FROM_ENGLISH.some(function (p) { return k.indexOf(p) === 0; }) || typeof en[k] !== "string") return;
        const s = en[k];
        if (!/\{[A-Za-z0-9_]+\}/.test(s)) { if (!exact.has(s)) exact.set(s, k); return; }
        const names = [];
        const re = "^" + s.split(/(\{[A-Za-z0-9_]+\})/).map(function (part) {
          const m = /^\{([A-Za-z0-9_]+)\}$/.exec(part);
          if (m) { names.push(m[1]); return "([\\s\\S]+?)"; }
          return escRe(part);
        }).join("") + "$";
        patterns.push({key: k, re: new RegExp(re), names: names, len: s.length});
      });
      patterns.sort(function (a, b) { return b.len - a.len; });
    }
    /* tx(text): English text from bridge.js, a stored load label or the server, in the current language; any other
     * text comes back unchanged. */
    function tx(text) {
      if (typeof text !== "string" || !text || cur === "en") return text;
      if (!exact) index();
      if (exact.has(text)) return t(exact.get(text));
      for (let i = 0; i < patterns.length; i++) {
        const p = patterns[i], m = p.re.exec(text);
        if (!m) continue;
        const vars = {};
        p.names.forEach(function (nm, j) { vars[nm] = m[j + 1]; });
        return t(p.key, vars);
      }
      return text;
    }

    /* The page's markup: data-i18n (inner HTML), data-i18n-init (inner HTML at start only: the script rewrites these),
     * data-i18n-title / -placeholder / -aria-label (attributes). */
    function apply(doc, withInit) {
      if (!doc || !doc.querySelectorAll) return;
      const set = function (sel, fn) { doc.querySelectorAll(sel).forEach(fn); };
      set("[data-i18n]", function (el) { el.innerHTML = th(el.getAttribute("data-i18n")); });
      if (withInit) set("[data-i18n-init]", function (el) { el.innerHTML = th(el.getAttribute("data-i18n-init")); });
      ["title", "placeholder", "aria-label"].forEach(function (a) {
        set("[data-i18n-" + a + "]", function (el) { el.setAttribute(a, t(el.getAttribute("data-i18n-" + a))); });
      });
      if (doc.documentElement) doc.documentElement.setAttribute("lang", cur);
    }

    setLang(lang || "en");
    return {
      t: t, th: th, tx: tx, raw: raw, apply: apply, setLang: setLang, available: available,
      lang: function () { return cur; },
      languages: function () { return LANGUAGES.filter(function (l) { return available.indexOf(l.code) >= 0; }); },
    };
  }

  /* The user's choice of language, kept only where storage exists: the standalone page. The add-on panel is an
   * opaque origin (no storage), so it never asks; any failure means "no choice kept". */
  // 0.12.15: the same two calls keep the viewer's panel and info-box choices (loadPref / savePref, any key)
  function loadPref(canStore, key) {
    if (!canStore) return null;
    try { return self.localStorage.getItem(key); } catch (e) { return null; }
  }
  function savePref(canStore, key, value) {
    if (!canStore) return false;
    try { self.localStorage.setItem(key, value); return true; } catch (e) { return false; }
  }
  function loadChoice(canStore) { return supported(loadPref(canStore, STORE_KEY)); }
  function saveChoice(canStore, code) { return savePref(canStore, STORE_KEY, code); }

  return {LANGUAGES: LANGUAGES, supported: supported, pick: pick, create: create, raw: raw,
          loadChoice: loadChoice, saveChoice: saveChoice, loadPref: loadPref, savePref: savePref};
});
