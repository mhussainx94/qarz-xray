// i18n.js — interface language (docs/SPEC.md §6.6). Built in Phase 3.
//
// Loads i18n/en.json and i18n/ur.json, exposes t(key, vars), switches <html lang dir>
// (en/ltr, ur/rtl) and remembers the choice in localStorage inside try/catch.
// Result texts (verdicts, findings, advice, errors) come from the API in both languages;
// pick the *_en or *_ur field for the active language instead of translating them here.

export {};
