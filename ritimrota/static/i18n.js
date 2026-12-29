/** Interface translations. Unknown keys fall back to the given text. */
const LANGS = ["tr", "en"];
const load = (lang) => fetch(`i18n/${lang}.json`).then((r) => r.json());
const dictionaries = Object.fromEntries(
  await Promise.all(LANGS.map(async (lang) => [lang, await load(lang)])),
);

const saved = localStorage.getItem("lang");
export let lang = LANGS.includes(saved) ? saved : navigator.language.startsWith("tr") ? "tr" : "en";

export function t(key, params = {}, fallback = key) {
  const text = dictionaries[lang][key] ?? fallback;
  return text.replace(/\{(\w+)\}/g, (whole, name) => params[name] ?? whole);
}

/** Texts that change at runtime register how to rebuild themselves. */
const live = new Map();
export function setText(id, build) {
  live.set(id, build);
  document.getElementById(id).textContent = build();
}

export function applyLanguage(next = lang) {
  lang = next;
  localStorage.setItem("lang", lang);
  document.documentElement.lang = lang;
  for (const node of document.querySelectorAll("[data-i18n]")) node.textContent = t(node.dataset.i18n);
  for (const node of document.querySelectorAll("[data-i18n-label]")) {
    node.setAttribute("aria-label", t(node.dataset.i18nLabel));
  }
  for (const [id, build] of live) document.getElementById(id).textContent = build();
}
