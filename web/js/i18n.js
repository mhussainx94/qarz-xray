// i18n.js — interface language (docs/SPEC.md §6.6).
//
// Loads i18n/en.json and i18n/ur.json, exposes t(key, vars), switches <html lang dir>
// (en/ltr, ur/rtl) and remembers the choice in localStorage inside try/catch.
// Result texts (verdicts, findings, advice, errors) come from the API in both languages;
// pick(obj, field) returns the *_en or *_ur field for the active language instead of
// translating them here.

export const LANGS = ["en", "ur"];
const DIR = { en: "ltr", ur: "rtl" };
const STORAGE_KEY = "qarzxray.lang";

const strings = { en: {}, ur: {} };
let current = "en";
const listeners = new Set();

/** Load both string tables. Throws if they can't be fetched (the shell can't render). */
export async function loadStrings() {
  const tables = await Promise.all(
    LANGS.map(async (lang) => {
      const response = await fetch(`i18n/${lang}.json`);
      if (!response.ok) throw new Error(`i18n ${lang}: HTTP ${response.status}`);
      return response.json();
    }),
  );
  LANGS.forEach((lang, i) => {
    strings[lang] = tables[i];
  });
}

/** The language remembered from the last visit, or English (the demo default). */
export function savedLang() {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    return LANGS.includes(value) ? value : "en";
  } catch {
    return "en"; // storage blocked (private mode, sandboxed frame)
  }
}

export function getLang() {
  return current;
}

export function otherLang() {
  return current === "en" ? "ur" : "en";
}

/** Switch language: <html lang dir>, document title, static [data-i18n] nodes, listeners. */
export function setLang(lang) {
  current = LANGS.includes(lang) ? lang : "en";
  const root = document.documentElement;
  root.lang = current;
  root.dir = DIR[current];
  try {
    window.localStorage.setItem(STORAGE_KEY, current);
  } catch {
    // Not remembering the choice is fine.
  }
  applyStatic(document);
  listeners.forEach((fn) => fn(current));
}

export function onLangChange(fn) {
  listeners.add(fn);
}

function lookup(key, lang = current) {
  const table = strings[lang];
  if (Object.hasOwn(table, key)) return table[key];
  if (Object.hasOwn(strings.en, key)) return strings.en[key];
  return key;
}

/** Interface text for `key` with {name} placeholders replaced by plain strings. */
export function t(key, vars = {}, lang = current) {
  return lookup(key, lang).replace(/\{(\w+)\}/g, (match, name) =>
    Object.hasOwn(vars, name) ? String(vars[name]) : match,
  );
}

/**
 * Interface text as a DocumentFragment. Each placeholder becomes its own element so data
 * (app names, dates, package IDs) is inserted with textContent and keeps its direction:
 * a var may be a Node (used as is) or a string (wrapped in <bdi>, or in an LTR span when
 * its name is listed in `ltr`).
 */
export function tf(key, vars = {}, ltr = []) {
  const fragment = document.createDocumentFragment();
  const parts = lookup(key).split(/(\{\w+\})/);
  for (const part of parts) {
    const name = /^\{(\w+)\}$/.exec(part)?.[1];
    if (name && Object.hasOwn(vars, name)) {
      const value = vars[name];
      if (value instanceof Node) {
        fragment.append(value);
      } else {
        const span = document.createElement(ltr.includes(name) ? "span" : "bdi");
        if (ltr.includes(name)) {
          span.className = "ltr";
          span.dir = "ltr";
        }
        span.textContent = String(value);
        fragment.append(span);
      }
    } else if (part) {
      fragment.append(document.createTextNode(part));
    }
  }
  return fragment;
}

/** The *_en or *_ur field of an API object (e.g. pick(verdict, "title")). */
export function pick(obj, field) {
  if (!obj) return "";
  return obj[`${field}_${current}`] ?? obj[`${field}_en`] ?? "";
}

/** A date such as "2026-09-11" shown as "11 Sept 2026" / Urdu month names. */
export function formatDate(iso) {
  if (!iso) return "";
  const date = new Date(`${String(iso).slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return String(iso);
  try {
    return new Intl.DateTimeFormat(current === "ur" ? "ur-PK" : "en-GB", {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    }).format(date);
  } catch {
    return String(iso).slice(0, 10);
  }
}

/** Fill [data-i18n] text and [data-i18n-aria-label] / [data-i18n-placeholder] attributes. */
export function applyStatic(root) {
  root.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.dataset.i18n);
  });
  root.querySelectorAll("[data-i18n-aria-label]").forEach((el) => {
    el.setAttribute("aria-label", t(el.dataset.i18nAriaLabel));
  });
  root.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.setAttribute("placeholder", t(el.dataset.i18nPlaceholder));
  });
  document.title = t("app.name");
}
