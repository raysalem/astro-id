// Panel words (docs/DETAILS.md "Panel words"): every key the page uses is in en.json, the markup's English equals
// en.json, bridge.js's words are in en.json, and every other bundle has the same keys and placeholders.
// Run: node --test tests/js/i18n.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {I18N, en, STATIC} = require("./i18n-env.js");

const html = fs.readFileSync(path.join(STATIC, "index.html"), "utf8");
const bridgeSrc = fs.readFileSync(path.join(STATIC, "bridge.js"), "utf8");
const B = require(path.join(STATIC, "bridge.js"));
const script = html.slice(html.indexOf("<!--ASTRO_I18N-->"));
const markup = html.slice(0, html.indexOf("<!--ASTRO_BRIDGE-->"));
const norm = (s) => String(s).replace(/\s+/g, " ").trim();
const forms = (v) => typeof v === "string" ? [v] : Object.values(v);
const holes = (v) => new Set(forms(v).flatMap((s) => [...s.matchAll(/\{([A-Za-z0-9_]+)\}/g)].map((m) => m[1])));
// keys reached only through tx() (English text from the bridge, a stored load label, the server)
const VIA_TX = /^(bridge|label|server)\./;
const NAMESPACES = new Set(Object.keys(en).map((k) => k.split(".")[0]));

function markupKeys() {
  const out = [];
  for (const m of markup.matchAll(/<(\w+)\b[^>]*?\sdata-i18n(?:-init)?="([^"]+)"[^>]*>([\s\S]*?)<\/\1>/g)) out.push({key: m[2], text: m[3], kind: "html"});
  for (const a of ["title", "placeholder", "aria-label"]) {
    for (const m of markup.matchAll(new RegExp(`<[^>]*\\sdata-i18n-${a}="([^"]+)"[^>]*>`, "g"))) {
      const v = new RegExp(`\\s${a}="([^"]*)"`).exec(m[0]);
      out.push({key: m[1], text: v ? v[1].replace(/&amp;/g, "&") : null, kind: a});
    }
  }
  return out;
}
function scriptKeys() {   // every string literal in the page script shaped like a key of a known namespace
  const out = new Set();
  for (const m of script.matchAll(/["'`]([a-z0-9_]+(?:\.[a-z0-9_]+)+)["'`]/g)) if (NAMESPACES.has(m[1].split(".")[0])) out.add(m[1]);
  return out;
}

test("every key the markup and the page script use is in en.json", () => {
  const missing = [...markupKeys().map((x) => x.key), ...scriptKeys()].filter((k) => !(k in en));
  assert.deepEqual([...new Set(missing)], []);
  // the calls themselves: t("key"...) / th("key"...) never name a key en.json lacks (also outside known namespaces)
  const called = [...script.matchAll(/\bt[hx]?\(\s*"([^"]+)"/g)].map((m) => m[1]).filter((k) => !/\s/.test(k));
  assert.deepEqual(called.filter((k) => !(k in en)), []);
});

test("the markup's English equals en.json (the page reads right before its script runs)", () => {
  for (const {key, text, kind} of markupKeys()) {
    assert.ok(key in en, key);
    assert.equal(typeof en[key], "string", key + " is not a plural");
    assert.equal(norm(en[key]), norm(text), `${key} (${kind})`);
  }
});

test("every en.json key is used (no dead words for translators)", () => {
  const used = new Set([...markupKeys().map((x) => x.key), ...scriptKeys()]);
  const dead = Object.keys(en).filter((k) => !VIA_TX.test(k) && !used.has(k));
  assert.deepEqual(dead, []);
});

test("bridge.js words are in en.json under bridge.*, word for word", () => {
  const words = [B.STALE, B.STALE_LOCAL, B.STALE_LOCKED_LOCAL, B.HICCUP, B.UNNAMED_ALBUM, B.UPDATE_NOTE, B.UPDATE_MANUAL, B.UPDATE_REOPEN,
                 B.UPDATE_FAILED, B.UPDATE_BROKEN, B.UPDATE_LOST, ...Object.values(B.UPDATE_WAIT), ...Object.values(B.UPDATE_NOTES)];
  const bridgeVals = new Set(Object.keys(en).filter((k) => k.startsWith("bridge.")).map((k) => en[k]));
  for (const w of words) assert.ok(bridgeVals.has(w), w);
  // the load label the bridge builds ("Album " + name) has its label.* pattern
  assert.match(bridgeSrc, /"Album " \+ nm/);
  assert.equal(en["label.album"], "Album {name}");
});

test("en.json: plurals have one and other; placeholders are {name}", () => {
  for (const [k, v] of Object.entries(en)) {
    if (typeof v === "string") { assert.doesNotMatch(v, /\{\s|\s\}|\{\{/, k); continue; }
    assert.deepEqual(Object.keys(v).sort(), ["one", "other"], k);
    assert.ok(holes(v).has("n"), k + ": a plural counts {n}");
  }
});

// docs/i18n-pending.md: "- `key`: new, why" lines (new keys not translated yet) and "changed" ones
const PENDING = [...fs.readFileSync(path.join(__dirname, "..", "..", "docs", "i18n-pending.md"), "utf8")
  .matchAll(/^- `([^`]+)`: (new|changed)\b/gm)].map((m) => ({key: m[1], kind: m[2]}));
const PENDING_NEW = new Set(PENDING.filter((p) => p.kind === "new").map((p) => p.key));

test("docs/i18n-pending.md names only keys en.json has; a pending key is new or changed, once", () => {
  for (const p of PENDING) assert.ok(p.key in en, `${p.key} is not in en.json`);
  assert.equal(new Set(PENDING.map((p) => p.key)).size, PENDING.length, "a key is listed once");
});

test("every other bundle present has en's keys (or a pending one) and placeholders", () => {
  const dir = path.join(STATIC, "i18n");
  const codes = I18N.LANGUAGES.map((l) => l.code);
  for (const f of fs.readdirSync(dir).filter((x) => x.endsWith(".json") && x !== "en.json")) {
    const code = f.slice(0, -5);
    assert.ok(codes.includes(code), `${f}: not one of ${codes.join(", ")}`);
    const b = JSON.parse(fs.readFileSync(path.join(dir, f), "utf8"));
    // owner 2026-12-16: translation is one pass per release; until then a key listed as new in
    // docs/i18n-pending.md may be missing (English shows). Nothing else may differ.
    const missing = Object.keys(en).filter((k) => !(k in b) && !PENDING_NEW.has(k));
    assert.deepEqual(missing, [], `${f}: keys of en.json missing and not pending in docs/i18n-pending.md`);
    assert.deepEqual(Object.keys(b).filter((k) => !(k in en)), [], `${f}: keys en.json does not have`);
    for (const [k, v] of Object.entries(b)) {
      assert.equal(typeof v === "string", typeof en[k] === "string", `${f} ${k}: plural where en has one (and back)`);
      if (typeof v !== "string") assert.ok(typeof v.other === "string", `${f} ${k}: a plural needs "other"`);
      assert.deepEqual([...holes(v)].sort(), [...holes(en[k])].sort(), `${f} ${k}: placeholders`);
    }
  }
});

test("t(): placeholders, plurals by language, English fallback, the key when nothing has it", () => {
  const w = I18N.create({en: {a: "Hi {name}", p: {one: "{n} photo", other: "{n} photos"}, only: "English"},
                         fr: {a: "Salut {name}", p: {one: "{n} photo", other: "{n} photos"}},
                         ja: {a: "{name}さん", p: {other: "{n}枚"}}}, "en");
  assert.equal(w.t("a", {name: "Ray"}), "Hi Ray");
  assert.equal(w.t("p", {n: 1}), "1 photo");
  assert.equal(w.t("p", {n: 0}), "0 photos");
  w.setLang("fr");
  assert.equal(w.t("p", {n: 0}), "0 photo", "French counts 0 as one");
  assert.equal(w.t("only"), "English", "missing in fr: English");
  assert.equal(w.t("nope"), "nope");
  w.setLang("ja");
  assert.equal(w.t("p", {n: 1}), "1枚");
  assert.equal(w.t("a", {name: "<b>"}), "<b>さん");
  assert.equal(w.th("a", {name: "<b>"}), "&lt;b&gt;さん", "th escapes values");
  assert.equal(w.th("a", {name: w.raw("<i>x</i>")}), "<i>x</i>さん", "raw() keeps markup");
  assert.equal(w.setLang("xx"), "en", "an unknown language is English");
});

test("tx(): English from the bridge, a stored label or the server, in the current language", () => {
  const w = I18N.create({en: {"bridge.x": "Astro is updating", "label.album": "Album {name}", "other.y": "Album {name}"},
                         de: {"bridge.x": "Astro wird aktualisiert", "label.album": "Album {name}"}}, "en");
  assert.equal(w.tx("Astro is updating"), "Astro is updating");
  w.setLang("de");
  assert.equal(w.tx("Astro is updating"), "Astro wird aktualisiert");
  assert.equal(w.tx("Album Trip 2024"), "Album Trip 2024");
  assert.equal(w.tx("a server message"), "a server message", "unknown text unchanged");
  assert.equal(w.tx(undefined), undefined);
});

test("pick(): the menu's choice > Facet's locale > the browser's languages > English; zh-* is zh", () => {
  const all = I18N.LANGUAGES.map((l) => l.code);
  assert.equal(I18N.pick({choice: "de", locale: "fr", browser: ["es"], available: all}), "de");
  assert.equal(I18N.pick({locale: "fr-CA", browser: ["es"], available: all}), "fr");
  assert.equal(I18N.pick({browser: ["xx", "zh-TW", "es"], available: all}), "zh");
  assert.equal(I18N.pick({browser: ["pt_BR"], available: all}), "pt");
  assert.equal(I18N.pick({browser: ["fr"], available: ["en"]}), "en", "no fr bundle: English");
  assert.equal(I18N.pick({}), "en");
  assert.deepEqual(all, ["en", "fr", "de", "it", "es", "pt", "zh", "ja", "ko"]);
});

test("apply(): markup words, init-only words, attributes and <html lang>", () => {
  const els = [];
  const mk = (attrs, html) => { const e = {attrs: Object.assign({}, attrs), innerHTML: html,
    getAttribute(a) { return this.attrs[a]; }, setAttribute(a, v) { this.attrs[a] = v; }}; els.push(e); return e; };
  const a = mk({"data-i18n": "k1"}, "old"), b = mk({"data-i18n-init": "k2"}, "old"), c = mk({"data-i18n-title": "k3", title: "x"}, "");
  const root = {attrs: {}, setAttribute(a2, v) { this.attrs[a2] = v; }};
  const doc = {documentElement: root, querySelectorAll(sel) {
    const attr = /^\[(.+)\]$/.exec(sel)[1];
    return els.filter((e) => attr in e.attrs);
  }};
  const w = I18N.create({en: {k1: "One", k2: "Two", k3: "Three"}, it: {k1: "Uno", k2: "Due", k3: "Tre <x>"}}, "it");
  w.apply(doc, false);
  assert.equal(a.innerHTML, "Uno"); assert.equal(b.innerHTML, "old", "init words only at start"); assert.equal(c.attrs.title, "Tre <x>");
  assert.equal(root.attrs.lang, "it");
  w.apply(doc, true);
  assert.equal(b.innerHTML, "Due");
});

test("the page: language menu, Facet's locale, storage only in standalone, <html lang>", () => {
  assert.match(html, /<select id="langSel"[^>]*hidden><\/select>/);
  assert.match(script, /const CAN_STORE = !NONCE;/);
  assert.match(script, /if \(ctx\.locale !== facetLocale\) \{ facetLocale = ctx\.locale; chooseLang\(\); \}/);
  assert.match(script, /chooseLang\(\);\s+\/\/ the words, before anything is drawn/);
  const i18nSrc = fs.readFileSync(path.join(STATIC, "i18n.js"), "utf8");
  // storage is touched only inside try, and only when the page says it may (standalone)
  for (const m of i18nSrc.matchAll(/localStorage/g)) {
    const before = i18nSrc.slice(Math.max(0, m.index - 120), m.index);
    assert.match(before, /if \(!canStore\) return [^;]+;\s+try \{ (return )?[^;]*$/, "guarded: " + before);
  }
  assert.equal(B.localeOf("fr"), "fr");
  assert.equal(B.localeOf("zh-Hans-CN"), "zh-Hans-CN");
  assert.equal(B.localeOf("<script>"), null);
  assert.equal(B.sanitizeContext({locale: "de"}).locale, "de");
});

test("0.13 preview: English only; the language menu stays hidden until the release translation pass", () => {
  assert.match(html, /const ENGLISH_ONLY = true;/);
  assert.match(html, /const code = ENGLISH_ONLY \? "en" : window\.AstroI18n\.pick\(/);
  assert.match(html, /sel\.hidden = ENGLISH_ONLY \|\| langs\.length < 2;/);
});
