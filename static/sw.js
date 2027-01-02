// Minimal service worker.
// - Precaches the app "shell" (CSS, htmx, icon, offline page) so the app opens offline.
// - Always asks the network first, so you never see stale words or stale CSS while online.
// - Word data is NOT cached: when offline you see the offline page instead of old data.
// Bump CACHE_NAME whenever you change the precached files below.
const CACHE_NAME = "sticky-v25";
const PRECACHE = [
  "/offline",
  "/static/style.css",
  "/static/htmx.min.js",
  "/static/fonts/onest-latin.woff2",
  "/static/fonts/onest-cyrillic.woff2",
  "/static/icons/icon-192.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);

  if (req.method !== "GET" || url.origin !== self.location.origin) return;
  if (req.headers.get("HX-Request")) return;   // live search / lookup: always the network

  event.respondWith(
    fetch(req)
      .then((res) => {
        if (res.ok && url.pathname.startsWith("/static/")) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
        }
        return res;
      })
      .catch(() =>
        caches.match(req).then(
          (hit) => hit || (req.mode === "navigate" ? caches.match("/offline") : Response.error())
        )
      )
  );
});
