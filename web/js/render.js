// render.js — pure functions that build DOM nodes (docs/SPEC.md §6.3, §7).
//
// SECURITY: app labels, package names and file names are attacker-controlled.
// Build every node with document.createElement + textContent.
// Never use innerHTML, outerHTML or insertAdjacentHTML with data (tested by TC-52).
//
// Each *View(...) returns a fresh element for <div id="view">. Views hold no state: app.js
// passes in the data and the event handlers.

import { formatDate, getLang, pick, t, tf } from "./i18n.js";

const SPRITE = "icons/lucide-sprite.svg";
const SVG_NS = "http://www.w3.org/2000/svg";
export const PROJECT_URL = "https://github.com/mhussainx94/qarz-xray";
const SECP_LIST_URL =
  "https://www.secp.gov.pk/document/digital-lending-apps-being-run-and-administered-by-duly-licensed-lending-nbfcs/";

const LEVEL_ICON = { RED: "octagon-x", ORANGE: "triangle-alert", GREEN: "circle-check" };
const STATUS_ICON = { LISTED: "circle-check", POSSIBLE_MATCH: "triangle-alert", NOT_LISTED: "octagon-x" };
const SEVERITY_RANK = { high: 0, medium: 1, low: 2 };
const TIER_RANK = { restricted: 0, high: 1, explain: 2 };
const FILE_ERRORS = new Set([
  "NOT_AN_APK",
  "FILE_TOO_LARGE",
  "SUSPICIOUS_ARCHIVE",
  "UNREADABLE_APK",
  "NO_FILE",
]);
const SHARE_LABEL_MAX = 60;

// --------------------------------------------------------------------------- primitives

/** Create an element. `props.text` sets textContent; other props become attributes. */
export function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "text") node.textContent = String(value);
    else if (key === "class") node.className = value;
    else if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), value);
    } else node.setAttribute(key, value === true ? "" : String(value));
  }
  for (const child of [].concat(children)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

/** A Lucide icon from the self-hosted sprite. Decorative unless `label` is given. */
export function icon(name, { label = null, flip = false, cls = "" } = {}) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", ["icon", flip ? "icon--flip" : "", cls].filter(Boolean).join(" "));
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("focusable", "false");
  if (label) {
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", label);
  } else {
    svg.setAttribute("aria-hidden", "true");
  }
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", `${SPRITE}#${String(name).replace(/[^a-z0-9-]/g, "")}`);
  svg.append(use);
  return svg;
}

/** Text that must stay left-to-right inside Urdu: numbers, packages, hashes, URLs. */
export function ltr(text, cls = "") {
  return el("span", { class: ["ltr", cls].filter(Boolean).join(" "), dir: "ltr", text });
}

function backButton(onBack) {
  return el("button", { type: "button", class: "back", onclick: onBack }, [
    icon("chevron-left", { flip: true }),
    el("span", { text: t("nav.back") }),
  ]);
}

function heading(text, props = {}) {
  return el("h1", { tabindex: "-1", ...props }, [text]);
}

/** A visually hidden file input plus the <label> that acts as its button (SPEC §6.7). */
export function fileButton({ id, text, onFile, disabled = false, variant = "secondary" }) {
  const input = el("input", {
    type: "file",
    id,
    class: "file-input",
    accept: ".apk,application/vnd.android.package-archive",
    disabled,
  });
  input.addEventListener("change", () => {
    const file = input.files && input.files[0];
    input.value = ""; // choosing the same file again still fires "change"
    if (file) onFile(file);
  });
  const label = el("label", { for: id, class: `btn btn--${variant} btn--block` }, [
    icon("file-up"),
    el("span", { text }),
  ]);
  return el("div", { class: "scan-block" }, [input, label]);
}

function trustList(asOf) {
  const items = [];
  if (asOf) {
    items.push(
      el("li", {}, [icon("badge-check"), el("span", {}, [tf("trust.source", { date: formatDate(asOf) })])]),
    );
  }
  items.push(el("li", {}, [icon("lock"), el("span", { text: t("trust.privacy") })]));
  return el("ul", { class: "trust" }, items);
}

function section(title, children, props = {}) {
  return el("section", props, [el("h2", { text: title }), ...children]);
}

// --------------------------------------------------------------------------- home

/**
 * Home: lookup form, APK scan, sample link, trust signals, how it works.
 * opts: { query, fieldError, asOf, onLookup(query), onScanFile(file), onSample() }
 */
export function homeView(opts) {
  const errorId = "query-error";
  const input = el("input", {
    type: "search",
    id: "query",
    name: "q",
    autocomplete: "off",
    autocapitalize: "off",
    spellcheck: "false",
    enterkeyhint: "search",
    maxlength: "500",
    placeholder: t("home.placeholder"),
    "aria-describedby": opts.fieldError ? `${errorId} query-hint` : "query-hint",
    "aria-invalid": opts.fieldError ? "true" : null,
  });
  input.value = opts.query || "";

  const form = el("form", { class: "lookup-form", role: "search", novalidate: true }, [
    el("label", { for: "query", class: "visually-hidden", text: t("home.placeholder") }),
    el("div", { class: "field" }, [icon("search"), input]),
    opts.fieldError
      ? el("p", { id: errorId, class: "field-error" }, [
          icon("circle-alert"),
          el("span", { text: t("error.empty_query") }),
        ])
      : null,
    el("p", { id: "query-hint", class: "muted small", text: t("home.examples") }),
    el("button", { type: "submit", class: "btn btn--primary btn--block" }, [
      el("span", { text: t("home.check") }),
    ]),
  ]);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    opts.onLookup(input.value);
  });

  return el("div", { class: "hero" }, [
    heading(t("home.tagline")),
    form,
    el("p", { class: "or", text: t("home.or") }),
    fileButton({ id: "apk-home", text: t("home.scan"), onFile: opts.onScanFile }),
    el("p", { class: "muted small", text: t("home.scan_hint") }),
    el("button", { type: "button", class: "link-btn sample-link", onclick: opts.onSample }, [
      icon("flask-conical"),
      el("span", { text: t("home.sample") }),
    ]),
    trustList(opts.asOf),
    section(t("home.how_title"), [
      el("ol", { class: "how" }, [
        el("li", { text: t("home.how_1") }),
        el("li", { text: t("home.how_2") }),
        el("li", { text: t("home.how_3") }),
      ]),
    ]),
  ]);
}

// --------------------------------------------------------------------------- lookup result

/**
 * Lookup result: status card, suggestions, list date, "scan the APK" call to action.
 * opts: { onBack(), onSuggestion(name), onScanFile(file) }
 */
export function lookupView(report, opts) {
  const match = report.whitelist || {};
  const status = match.status in STATUS_ICON ? match.status : "NOT_LISTED";
  const entry = match.entry;

  const card = el("section", { class: `status-card status-card--${status}`, role: "status" }, [
    heading("", {}),
    el("p", { class: "muted" }, [tf("lookup.you_searched", { query: report.query })]),
    el("p", { text: pick(report, "status_text") }),
  ]);
  const h1 = card.querySelector("h1");
  h1.append(icon(STATUS_ICON[status]), el("span", { text: t(`lookup.status.${status}`) }));

  if (status === "LISTED" && entry) {
    card.append(
      el("div", { class: "listed-app" }, [
        el("strong", {}, [el("bdi", { text: entry.app_name })]),
        el("span", {}, [tf("lookup.nbfc", { nbfc: entry.nbfc })]),
      ]),
    );
  }

  const suggestions = Array.isArray(match.suggestions) ? match.suggestions : [];
  if (status !== "LISTED" && suggestions.length) {
    card.append(
      el("p", { class: "muted small", text: t("lookup.suggestion_hint") }),
      el(
        "ul",
        { class: "chips" },
        suggestions.map((s) =>
          el("li", {}, [
            el("button", { type: "button", class: "chip", onclick: () => opts.onSuggestion(s.app_name) }, [
              el("bdi", { text: s.app_name }),
            ]),
          ]),
        ),
      ),
    );
  }
  if (report.meta?.whitelist_as_of) {
    card.append(
      el("p", { class: "muted small" }, [tf("trust.source", { date: formatDate(report.meta.whitelist_as_of) })]),
    );
  }

  return el("div", { class: "view-inner" }, [
    backButton(opts.onBack),
    card,
    section(t("lookup.deep_scan"), [
      el("p", { text: t("lookup.scan_why") }),
      fileButton({ id: "apk-lookup", text: t("home.scan"), onFile: opts.onScanFile, variant: "primary" }),
      el("p", { class: "muted small", text: t("home.scan_hint") }),
    ]),
  ]);
}

// --------------------------------------------------------------------------- loading

/**
 * Scanning / checking steps. steps: [{ key, state: "pending" | "active" | "done" }].
 * opts: { title, fileName, onBack() }
 */
export function loadingView(steps, opts) {
  return el("div", { class: "view-inner", "aria-busy": "true" }, [
    backButton(opts.onBack),
    el("section", { class: "card" }, [
      heading(opts.title),
      opts.fileName
        ? el("p", { class: "muted small file-name" }, [tf("report.scanned_file", { name: opts.fileName }, ["name"])])
        : null,
      el(
        "ol",
        { class: "progress" },
        steps.map((step) =>
          el("li", { "data-state": step.state }, [
            el("span", { class: "progress__mark" }, [step.state === "done" ? icon("check") : null]),
            el("span", { text: t(step.key) }),
          ]),
        ),
      ),
    ]),
  ]);
}

// --------------------------------------------------------------------------- report

function appLine(app) {
  const parts = [el("bdi", { text: app.label || app.package })];
  if (app.version_name) {
    parts.push(" · ", el("span", {}, [tf("report.version_short", { version: app.version_name }, ["version"])]));
  }
  return el("p", { class: "verdict__app" }, parts);
}

function meter(score, level) {
  const value = Math.max(0, Math.min(100, Number(score) || 0));
  const fill = el("span", { class: "meter__fill" });
  fill.style.inlineSize = `calc(${value}% - 6px)`; // CSSOM, allowed by the CSP
  return el("div", { class: "meter" }, [
    el("span", { text: t("report.risk") }),
    el(
      "div",
      {
        class: "meter__track",
        role: "meter",
        "aria-valuemin": "0",
        "aria-valuemax": "100",
        "aria-valuenow": String(value),
        "aria-label": t("report.risk_aria", { score: value }),
        "data-level": level,
      },
      [fill],
    ),
    el("span", { class: "meter__value", dir: "ltr", text: t("report.score", { score: value }, "en") }),
  ]);
}

function verdictBanner(report) {
  const verdict = report.verdict;
  const level = verdict.level in LEVEL_ICON ? verdict.level : "RED";
  return el("section", { class: `verdict verdict--${level}`, role: "status", "aria-live": "polite" }, [
    el("p", { class: "verdict__level" }, [
      icon(LEVEL_ICON[level]),
      el("span", { text: t(`verdict.level.${level}`) }),
    ]),
    heading(pick(verdict, "title"), { id: "verdict-title" }),
    appLine(report.app),
    meter(verdict.score, level),
    el("p", { class: "verdict__summary", text: pick(verdict, "summary") }),
  ]);
}

function capabilityItem(cap) {
  return el("li", { class: `item item--${cap.severity}` }, [
    el("span", { class: "item__icon" }, [icon(cap.icon)]),
    el("div", { class: "item__body" }, [
      el("p", { class: "item__title", text: pick(cap, "title") }),
      el("p", { class: "item__why", text: pick(cap, "why") }),
    ]),
  ]);
}

function findingItem(finding) {
  const tierClass = finding.tier === "high" ? "high-tier" : finding.tier;
  return el("li", { class: `item item--${tierClass}` }, [
    el("span", { class: "item__icon" }, [icon(finding.icon)]),
    el("div", { class: "item__body" }, [
      el("p", { class: "item__title", text: pick(finding, "title") }),
      el("span", { class: `tag tag--${finding.tier}`, text: t(`tier.${finding.tier}`) }),
      el("p", { class: "item__why", text: pick(finding, "why") }),
    ]),
  ]);
}

function secpStatus(report) {
  const match = report.whitelist || {};
  const asOf = report.meta?.whitelist_as_of;
  const lines = [];
  if (match.status === "LISTED" && match.entry) {
    lines.push(
      el("p", { class: "status-line status-line--LISTED" }, [
        icon("circle-check"),
        el("span", {}, [tf("report.secp_listed", { nbfc: match.entry.nbfc })]),
      ]),
    );
    if (report.verdict.reason === "NOT_OFFICIAL_BUILD") {
      lines.push(
        el("p", { class: "status-line status-line--warn" }, [
          icon("triangle-alert"),
          el("span", {}, [tf("report.secp_package_match", { app: match.entry.app_name })]),
        ]),
      );
    }
  } else {
    lines.push(
      el("p", { class: "status-line status-line--NOT_LISTED" }, [
        icon("octagon-x"),
        el("span", {}, [tf("report.secp_not_listed", { date: formatDate(asOf) })]),
      ]),
    );
    if (match.similar_to) {
      lines.push(
        el("p", { class: "status-line status-line--warn" }, [
          icon("triangle-alert"),
          el("span", {}, [tf("report.similar_to", { app: match.similar_to.app_name })]),
        ]),
      );
    }
  }
  if (asOf) lines.push(el("p", { class: "muted small" }, [tf("trust.source", { date: formatDate(asOf) })]));
  return section(t("report.secp_status"), lines);
}

/** WhatsApp link with only: app label, verdict title, list date, project link (SPEC §6.10). */
export function shareUrl(report) {
  const label = String(report.app.label || report.app.package).slice(0, SHARE_LABEL_MAX);
  const text = t("share.text", {
    app: label,
    verdict: pick(report.verdict, "title"),
    date: formatDate(report.meta?.whitelist_as_of),
    link: PROJECT_URL,
  });
  return `https://wa.me/?text=${encodeURIComponent(text)}`;
}

function techRow(label, value) {
  return [el("dt", { text: label }), el("dd", {}, [value])];
}

function techDetails(report) {
  const app = report.app;
  const sdk = `${app.min_sdk ?? "—"} / ${app.target_sdk ?? "—"}`;
  const certs = app.signed && app.cert_sha256?.length
    ? el("ul", { class: "code-list" }, app.cert_sha256.map((c) => el("li", {}, [ltr(c, "code")])))
    : el("span", { text: t("report.unsigned") });
  const flagged = report.findings.map((f) => f.permission);
  const list = (items) =>
    el("ul", { class: "code-list" }, items.map((p) => el("li", {}, [ltr(p, "code")])));
  const rows = [
    ...techRow(t("report.package"), ltr(app.package, "code")),
    ...techRow(t("report.version"), ltr(`${app.version_name ?? "—"}${app.version_code != null ? ` (${app.version_code})` : ""}`)),
    ...techRow(t("report.sdk"), ltr(sdk)),
    ...techRow(t("report.sha256"), ltr(app.sha256, "code")),
    ...techRow(t("report.certificate"), certs),
  ];
  if (flagged.length) rows.push(...techRow(t("report.flagged_permissions"), list(flagged)));
  if (report.other_permissions?.length) {
    rows.push(...techRow(t("report.other_permissions"), list(report.other_permissions)));
  }
  rows.push(...techRow(t("report.rules_version"), ltr(report.meta?.rules_version ?? "—")));
  return el("details", { class: "tech" }, [
    el("summary", {}, [el("span", { text: t("report.tech") }), icon("chevron-down")]),
    el("dl", {}, rows),
  ]);
}

/**
 * The full report (SPEC §6.3 order): banner → capabilities → findings → SECP status →
 * advice → actions → technical details → sources.
 * opts: { sample: name | null, onBack(), onAnother(), onSample(name), sourceUrl }
 */
export function reportView(report, opts) {
  const nodes = [backButton(opts.onBack)];

  if (opts.sample) {
    nodes.push(
      el("p", { class: "sample-badge" }, [icon("flask-conical"), el("span", { text: t("report.sample_badge") })]),
    );
  }
  nodes.push(verdictBanner(report));

  const capabilities = [...(report.capabilities || [])].sort(
    (a, b) => (SEVERITY_RANK[a.severity] ?? 9) - (SEVERITY_RANK[b.severity] ?? 9),
  );
  nodes.push(
    section(t("report.can_do"), [
      capabilities.length
        ? el("ul", { class: "items" }, capabilities.map(capabilityItem))
        : el("p", { class: "muted", text: t("report.no_capabilities") }),
    ]),
  );

  const findings = [...(report.findings || [])].sort(
    (a, b) => (TIER_RANK[a.tier] ?? 9) - (TIER_RANK[b.tier] ?? 9),
  );
  nodes.push(
    section(t("report.findings"), [
      findings.length
        ? el("ul", { class: "items" }, findings.map(findingItem))
        : el("p", { class: "muted", text: t("report.no_findings") }),
    ]),
  );

  nodes.push(secpStatus(report));

  const advice = getLang() === "ur" ? report.verdict.advice_ur : report.verdict.advice_en;
  nodes.push(
    section(t("report.advice"), [el("ol", { class: "advice" }, (advice || []).map((a) => el("li", { text: a })))]),
  );

  nodes.push(
    el("div", { class: "actions" }, [
      el("a", { class: "btn btn--whatsapp", href: shareUrl(report), target: "_blank", rel: "noopener noreferrer" }, [
        icon("message-circle"),
        el("span", { text: t("action.share") }),
      ]),
      el("button", { type: "button", class: "btn btn--secondary", onclick: opts.onAnother }, [
        icon("refresh-cw"),
        el("span", { text: t("action.another") }),
      ]),
    ]),
  );

  if (opts.sample) {
    const others = ["red", "orange", "green"].filter((n) => n !== opts.sample);
    const level = { red: "RED", orange: "ORANGE", green: "GREEN" };
    nodes.push(
      el("p", { class: "sample-switch" }, [
        el("span", { text: t("sample.switch") }),
        ...others.map((name) =>
          el("button", { type: "button", class: "chip", onclick: () => opts.onSample(name) }, [
            t(`verdict.level.${level[name]}`),
          ]),
        ),
      ]),
    );
  }

  nodes.push(techDetails(report));
  nodes.push(sourcesBlock(report.meta?.whitelist_as_of, opts.sourceUrl));
  return el("div", { class: "view-inner" }, nodes);
}

function sourcesBlock(asOf, sourceUrl) {
  return section(t("report.sources"), [
    el("p", { class: "small" }, [
      el("a", { href: safeHttpsUrl(sourceUrl) || SECP_LIST_URL, target: "_blank", rel: "noopener noreferrer" }, [
        tf("trust.source", { date: formatDate(asOf) }),
      ]),
    ]),
    el("p", { class: "small" }, [el("a", { href: "#/about", text: t("nav.about") })]),
  ]);
}

/** Only https:// links from data are turned into hrefs. */
function safeHttpsUrl(value) {
  try {
    const url = new URL(String(value));
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

// --------------------------------------------------------------------------- error

export function isFileError(err) {
  return err?.kind === "api" && FILE_ERRORS.has(err.code);
}

/** Message for any ClientError: the server's bilingual text, or an interface string. */
export function errorMessage(err) {
  if (err?.kind === "api" && err.message_en) {
    return getLang() === "ur" && err.message_ur ? err.message_ur : err.message_en;
  }
  if (err?.kind === "offline") return t("error.offline");
  if (err?.kind === "timeout") return t("error.timeout");
  return t("error.generic");
}

function errorHint(err) {
  if (err?.kind === "offline") return t("error.hint.offline");
  const key = `error.hint.${err?.code}`;
  const hint = t(key);
  return hint === key ? t("error.hint.default") : hint;
}

/**
 * Friendly error state with a hint and the right next step (SPEC §6.4).
 * opts: { onBack(), onRetry() | null, onScanFile(file), onSample(), onHome() }
 */
export function errorView(err, opts) {
  const actions = [];
  if (isFileError(err)) {
    actions.push(fileButton({ id: "apk-retry", text: t("action.choose_file"), onFile: opts.onScanFile, variant: "primary" }));
  } else if (opts.onRetry) {
    actions.push(
      el("button", { type: "button", class: "btn btn--primary btn--block", onclick: opts.onRetry }, [
        icon("refresh-cw"),
        el("span", { text: t("action.retry") }),
      ]),
    );
  }
  actions.push(
    el("button", { type: "button", class: "btn btn--secondary btn--block", onclick: opts.onHome }, [
      el("span", { text: t("action.another") }),
    ]),
  );
  if (err?.kind === "offline" || err?.kind === "timeout") {
    actions.push(
      el("button", { type: "button", class: "link-btn sample-link", onclick: opts.onSample }, [
        icon("flask-conical"),
        el("span", { text: t("home.sample") }),
      ]),
    );
  }
  const iconName = err?.kind === "offline" ? "wifi-off" : "circle-alert";
  const h1 = heading("");
  h1.append(icon(iconName), el("span", { text: errorMessage(err) }));
  return el("div", { class: "view-inner" }, [
    backButton(opts.onBack),
    el("section", { class: "error-card", role: "alert" }, [h1, el("p", { text: errorHint(err) })]),
    el("div", { class: "lookup-form" }, actions),
  ]);
}

// --------------------------------------------------------------------------- about

/** About & sources. meta: /api/whitelist/meta (may be null offline); rulesVersion optional. */
export function aboutView(meta, opts) {
  const asOf = meta?.as_of;
  const block = (title, body, extra = []) => el("section", {}, [el("h2", { text: title }), el("p", { text: body }), ...extra]);
  const link = (href, text) =>
    el("p", {}, [
      el("a", { href, target: "_blank", rel: "noopener noreferrer" }, [
        el("span", { text }),
        " ",
        icon("external-link"),
      ]),
    ]);
  return el("div", { class: "view-inner prose" }, [
    backButton(opts.onBack),
    heading(t("about.title")),
    block(t("about.checks_title"), t("about.checks_body")),
    block(t("about.limits_title"), t("about.limits_body")),
    el("section", {}, [
      el("h2", { text: t("about.sources_title") }),
      el("p", {}, [tf("about.sources_body", { date: asOf ? formatDate(asOf) : "—" })]),
      link(safeHttpsUrl(meta?.source_url) || SECP_LIST_URL, t("about.source_link")),
    ]),
    block(t("about.rules_title"), t("about.rules_body")),
    block(t("about.privacy_title"), t("about.privacy_body")),
    block(t("about.open_source_title"), t("about.open_source_body"), [link(PROJECT_URL, t("about.code_link"))]),
    block(t("about.credits_title"), t("about.credits_body")),
    el("p", { class: "muted", text: t("footer.disclaimer") }),
  ]);
}
