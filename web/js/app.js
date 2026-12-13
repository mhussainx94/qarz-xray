// app.js — state machine and hash router (docs/SPEC.md §6.2–6.4). Built in Phase 3.
//
// States: idle -> loading -> lookup_result | report | error
// Routes: #/ (home), #/result, #/about — browser Back must work.
// Wires the language toggle (i18n.js), API calls (api.js) and rendering (render.js).

export {};
