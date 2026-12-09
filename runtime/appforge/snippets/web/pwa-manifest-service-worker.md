# PWA manifest and service worker with versioned cache

## When to use
Make a static web app installable and work offline: the app shell is cached on install, and old caches are removed when you bump the version.

## Files to change
- `manifest.webmanifest` - already in the web-app template; keep `start_url` and `display: standalone`.
- `sw.js` (new, at site root so its scope covers the app) - paste the code below.
- `app.js` - register it: `if ("serviceWorker" in navigator) navigator.serviceWorker.register("./sw.js");`

## Code
```javascript
// sw.js - cache-first for the app shell, network for everything else.
const VERSION = "v3"; // bump on every release that changes a shell file
const CACHE = `myapp-${VERSION}`;
const SHELL = ["./", "./index.html", "./app.js", "./logic.mjs", "./style.css", "./icon.svg", "./manifest.webmanifest"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((names) =>
      Promise.all(names.filter((n) => n.startsWith("myapp-") && n !== CACHE).map((n) => caches.delete(n)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  event.respondWith(
    caches.match(event.request).then((hit) => {
      if (hit) return hit;
      return fetch(event.request).then((res) => {
        if (res.ok && new URL(event.request.url).origin === self.location.origin) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(event.request, copy));
        }
        return res;
      });
    })
  );
});
```

## Test idea
Serve the folder with `python -m http.server 8080`, open DevTools > Application > Service Workers, confirm "activated", then toggle Offline and reload: the page must still load. Check `CACHE` lists `SHELL` files.

## DEMANDS line example
`ui: "Install"` absent is fine; instead `file: "sw.js"` plus manual check that reload works offline.

## Pitfalls
- Service workers require HTTPS or `localhost`; `file://` pages cannot register one.
- Forgetting to bump `VERSION` means users keep the old shell until the cache is cleared by hand.
- Cache only same-origin responses; caching cross-origin opaque responses wastes quota.
