// sw.js — app-shell cache for the installable app (docs/SPEC.md §6.9).
//
// Caches only the app shell (HTML, CSS, JS, fonts, icons, i18n, samples) under a versioned
// cache name; /api/* is never cached (network only). Bump CACHE_VERSION on every release.
// Pages are network-first (so a new version shows up), everything else cache-first.

const CACHE_VERSION = "qarzxray-shell-v1";

const SHELL = [
  "./",
  "index.html",
  "manifest.webmanifest",
  "css/styles.css",
  "js/app.js",
  "js/api.js",
  "js/i18n.js",
  "js/render.js",
  "i18n/en.json",
  "i18n/ur.json",
  "samples/sample-red.json",
  "samples/sample-orange.json",
  "samples/sample-green.json",
  "fonts/inter-latin-400-normal.woff2",
  "fonts/inter-latin-600-normal.woff2",
  "fonts/inter-latin-700-normal.woff2",
  "fonts/noto-nastaliq-urdu-arabic-400-normal.woff2",
  "fonts/noto-nastaliq-urdu-arabic-700-normal.woff2",
  "icons/lucide-sprite.svg",
  "icons/logo.svg",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "icons/icon-maskable-512.png",
  "icons/apple-touch-icon.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_VERSION)
      .then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key.startsWith("qarzxray-") && key !== CACHE_VERSION)
            .map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return; // network only, never cached

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(CACHE_VERSION).then((cache) => cache.put("index.html", copy));
          }
          return response;
        })
        .catch(() => caches.match("index.html")),
    );
    return;
  }

  event.respondWith(
    caches.match(request, { ignoreSearch: true }).then((cached) => cached || fetch(request)),
  );
});
