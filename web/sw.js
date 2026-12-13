// sw.js — app-shell cache for the installable app (docs/SPEC.md §6.9). Built in Phase 3.
//
// Cache only the app shell (HTML, CSS, JS, fonts, icons, i18n, samples) under a versioned
// cache name; never cache /api/* responses. Bump the version on every release.
// Not registered yet — app.js registers it once Phase 3 is done.
