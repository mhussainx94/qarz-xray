// app.js — state machine and hash router (docs/SPEC.md §6.2–6.4).
//
// States: idle -> loading -> lookup_result | report | error
// Routes: #/ (home), #/result, #/about — browser Back works.
// Wires the language toggle (i18n.js), API calls (api.js) and rendering (render.js).

import * as api from "./api.js";
import {
  applyStatic,
  getLang,
  loadStrings,
  onLangChange,
  otherLang,
  savedLang,
  setLang,
  t,
} from "./i18n.js";
import { aboutView, errorView, homeView, loadingView, lookupView, reportView } from "./render.js";

const ROUTES = { home: "#/", result: "#/result", about: "#/about" };
const STEP_DELAY_MS = 260; // steps tick one by one once the answer is in (no fake waiting before)
const SCAN_STEPS = ["scan.step_read", "scan.step_list", "scan.step_perms"];
const LOOKUP_STEPS = ["scan.step_list"];

const state = {
  status: "idle", // idle | loading | lookup_result | report | error
  query: "",
  fieldError: false,
  lookup: null,
  report: null,
  sample: null, // sample name when the report is a sample
  error: null,
  loading: null, // { title, steps: [{ key, state }], fileName }
  retry: null, // function that repeats the last request
  meta: null, // /api/whitelist/meta, null until loaded (or offline)
  controller: null, // AbortController of the request in flight
};

let movedInApp = false; // true once we pushed a history entry ourselves
let initialFocusDone = false;

// --------------------------------------------------------------------------- routing

function currentRoute() {
  const hash = window.location.hash;
  if (hash === ROUTES.about) return "about";
  if (hash === ROUTES.result) return "result";
  return "home";
}

function go(route) {
  const target = ROUTES[route];
  if (window.location.hash === target) {
    render({ focus: "heading" });
  } else {
    movedInApp = true;
    window.location.hash = target; // hashchange renders
  }
}

function back() {
  if (movedInApp && window.history.length > 1) window.history.back();
  else window.location.replace(ROUTES.home);
}

function cancelRequest() {
  if (state.controller) state.controller.abort();
  state.controller = null;
}

function resetToIdle() {
  cancelRequest();
  Object.assign(state, { status: "idle", lookup: null, report: null, sample: null, error: null, loading: null });
}

// --------------------------------------------------------------------------- rendering

const view = () => document.getElementById("view");

function render({ focus = null } = {}) {
  const route = currentRoute();
  let node;
  if (route === "about") {
    node = aboutView(state.meta, { onBack: back });
  } else if (route === "result") {
    node = resultNode();
    if (!node) {
      window.location.replace(ROUTES.home); // e.g. a reload on #/result: nothing to show
      return;
    }
  } else {
    node = homeView({
      query: state.query,
      fieldError: state.fieldError,
      asOf: state.meta?.as_of,
      onLookup: startLookup,
      onScanFile: startScan,
      onSample: () => openSample("red"),
    });
  }
  view().replaceChildren(node);
  applyFocus(focus, route);
}

function resultNode() {
  const common = { onBack: back };
  switch (state.status) {
    case "loading":
      return loadingView(state.loading.steps, { ...common, title: state.loading.title, fileName: state.loading.fileName });
    case "lookup_result":
      return lookupView(state.lookup, { ...common, onSuggestion: startLookup, onScanFile: startScan });
    case "report":
      return reportView(state.report, {
        ...common,
        sample: state.sample,
        sourceUrl: state.meta?.source_url,
        onAnother: goHome,
        onSample: openSample,
      });
    case "error":
      return errorView(state.error, {
        ...common,
        onRetry: state.retry,
        onScanFile: startScan,
        onSample: () => openSample("red"),
        onHome: goHome,
      });
    default:
      return null;
  }
}

function applyFocus(focus, route) {
  if (!initialFocusDone) {
    initialFocusDone = true;
    // Empty state: focus the search box on desktop only (no surprise keyboard on phones).
    if (route === "home" && window.matchMedia("(pointer: fine)").matches) {
      document.getElementById("query")?.focus();
      return;
    }
  }
  if (focus === "input") {
    document.getElementById("query")?.focus();
  } else if (focus === "heading") {
    const h1 = view().querySelector("h1");
    h1?.focus({ preventScroll: true });
    window.scrollTo({ top: 0 });
  }
}

function goHome() {
  resetToIdle();
  state.query = "";
  state.fieldError = false;
  go("home");
}

// --------------------------------------------------------------------------- actions

function setLoading(title, keys, fileName = null) {
  cancelRequest();
  state.controller = new AbortController();
  state.status = "loading";
  state.error = null;
  state.loading = {
    title,
    fileName,
    steps: keys.map((key, i) => ({ key, state: i === 0 ? "active" : "pending" })),
  };
  return state.controller.signal;
}

const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, reducedMotion() ? 0 : ms));

/** Tick the remaining steps one by one, re-rendering the step list without moving focus. */
async function finishSteps(signal) {
  const steps = state.loading.steps;
  for (let i = 0; i < steps.length; i += 1) {
    if (signal.aborted) return;
    steps[i].state = "done";
    if (steps[i + 1]) steps[i + 1].state = "active";
    if (currentRoute() === "result") render();
    if (steps[i + 1]) await pause(STEP_DELAY_MS);
  }
  await pause(STEP_DELAY_MS / 2);
}

function showError(err, signal) {
  if (signal.aborted) return;
  state.status = "error";
  state.error = err;
  state.controller = null;
  if (currentRoute() === "result") render({ focus: "heading" });
}

async function startLookup(rawQuery) {
  const query = String(rawQuery ?? "").trim();
  state.query = query;
  if (!query) {
    state.fieldError = true;
    if (currentRoute() === "home") render({ focus: "input" });
    else go("home");
    return;
  }
  state.fieldError = false;
  const signal = setLoading(t("home.check"), LOOKUP_STEPS);
  state.retry = () => startLookup(query);
  go("result");
  try {
    const result = await api.lookup(query, signal);
    await finishSteps(signal);
    if (signal.aborted) return;
    Object.assign(state, { status: "lookup_result", lookup: result, report: null, sample: null, controller: null });
    if (currentRoute() === "result") render({ focus: "heading" });
  } catch (err) {
    showError(err, signal);
  }
}

async function startScan(file) {
  const signal = setLoading(t("scan.title"), SCAN_STEPS, file.name || null);
  state.retry = () => startScan(file);
  go("result");
  try {
    const result = await api.scan(file, signal);
    await finishSteps(signal);
    if (signal.aborted) return;
    Object.assign(state, { status: "report", report: result, sample: null, controller: null });
    if (currentRoute() === "result") render({ focus: "heading" });
  } catch (err) {
    showError(err, signal);
  }
}

async function openSample(name) {
  cancelRequest();
  state.controller = new AbortController();
  const { signal } = state.controller;
  state.retry = () => openSample(name);
  try {
    const result = await api.sample(name, signal);
    if (signal.aborted) return;
    Object.assign(state, { status: "report", report: result, sample: name, error: null, controller: null });
  } catch (err) {
    if (signal.aborted) return;
    Object.assign(state, { status: "error", error: err, controller: null });
  }
  go("result");
}

async function loadMeta() {
  try {
    state.meta = await api.meta();
    if (currentRoute() !== "result") render();
  } catch {
    state.meta = null; // offline: the home page simply shows no list date
  }
}

// --------------------------------------------------------------------------- start

function updateToggle() {
  const toggle = document.getElementById("lang-toggle");
  toggle.lang = otherLang(); // the button names the other language, in that language
}

function registerServiceWorker() {
  if (!("serviceWorker" in navigator) || !window.isSecureContext) return;
  navigator.serviceWorker.register("sw.js").catch(() => {
    // The app works without offline support.
  });
}

async function start() {
  await loadStrings();
  setLang(savedLang());
  updateToggle();
  onLangChange(() => {
    updateToggle();
    render();
  });
  document.getElementById("lang-toggle").addEventListener("click", () => setLang(otherLang()));
  window.addEventListener("hashchange", () => {
    if (currentRoute() === "home" && state.status === "loading") resetToIdle();
    render({ focus: "heading" });
  });
  applyStatic(document);
  render();
  loadMeta();
  registerServiceWorker();
  document.documentElement.dataset.ready = getLang(); // marker for the E2E tests
}

start().catch(() => {
  // i18n could not load (offline without a cached shell). Nothing bilingual to show.
  document.documentElement.dataset.ready = "failed";
});
