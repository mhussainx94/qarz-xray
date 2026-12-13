// api.js — calls to /api/* (docs/SPEC.md §4).
//
// lookup(query) -> LookupReport      GET  /api/lookup?q=
// scan(file)    -> ScanReport        POST /api/scan (multipart field "file")
// meta()        -> whitelist meta    GET  /api/whitelist/meta
// sample(name)  -> ScanReport        GET  samples/sample-<name>.json (static, works offline)
//
// Every failure becomes one error object the UI can display:
//   { kind: "api", code, status, message_en, message_ur }   the server's bilingual message
//   { kind: "offline" | "timeout" | "generic", code: null }  texts from i18n (error.*)
// Each call takes an optional AbortSignal so the app can cancel it (e.g. on Back).

const TIMEOUT_MS = { lookup: 15000, scan: 90000, meta: 8000, sample: 8000 };
export const SAMPLE_NAMES = ["red", "orange", "green"];

export class ClientError extends Error {
  constructor(kind, details = {}) {
    super(details.code || kind);
    this.kind = kind;
    this.code = details.code ?? null;
    this.status = details.status ?? null;
    this.message_en = details.message_en ?? null;
    this.message_ur = details.message_ur ?? null;
  }
}

function isApiErrorBody(body) {
  const error = body && typeof body === "object" ? body.error : null;
  return Boolean(
    error && typeof error.code === "string" && typeof error.message_en === "string",
  );
}

async function request(url, options, timeoutMs, outerSignal) {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const relayAbort = () => controller.abort();
  outerSignal?.addEventListener("abort", relayAbort, { once: true });

  let response;
  try {
    response = await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (outerSignal?.aborted) throw err; // cancelled by the user: the caller ignores it
    throw new ClientError(timedOut ? "timeout" : "offline");
  } finally {
    clearTimeout(timer);
    outerSignal?.removeEventListener("abort", relayAbort);
  }

  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (response.ok && body && !isApiErrorBody(body)) return body;
  if (isApiErrorBody(body)) {
    throw new ClientError("api", { ...body.error, status: response.status });
  }
  // A proxy page, an empty body or a server that is starting: nothing bilingual to show.
  throw new ClientError(response.status >= 500 || response.status === 0 ? "offline" : "generic");
}

export function lookup(query, signal) {
  const url = `/api/lookup?q=${encodeURIComponent(query)}`;
  return request(url, { headers: { Accept: "application/json" } }, TIMEOUT_MS.lookup, signal);
}

export function scan(file, signal) {
  const form = new FormData();
  form.append("file", file, file.name || "upload.apk");
  return request(
    "/api/scan",
    { method: "POST", body: form, headers: { Accept: "application/json" } },
    TIMEOUT_MS.scan,
    signal,
  );
}

export function meta(signal) {
  return request("/api/whitelist/meta", {}, TIMEOUT_MS.meta, signal);
}

export function sample(name, signal) {
  const safe = SAMPLE_NAMES.includes(name) ? name : "red";
  return request(`samples/sample-${safe}.json`, {}, TIMEOUT_MS.sample, signal);
}
