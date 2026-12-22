// The panel's word helpers (t, th, tx, raw) as globals with the English bundle, for the tests that evaluate slices
// of index.html with new Function(): the page defines them once at the top of its script (I18N).
"use strict";
const fs = require("node:fs");
const path = require("node:path");

const STATIC = path.join(__dirname, "..", "..", "astro_id", "facet", "static");
const I18N = require(path.join(STATIC, "i18n.js"));
const en = JSON.parse(fs.readFileSync(path.join(STATIC, "i18n", "en.json"), "utf8"));
const words = I18N.create({en}, "en");
Object.assign(globalThis, {t: words.t, th: words.th, tx: words.tx, raw: words.raw, I18N: words});
module.exports = {I18N, en, words, STATIC};
