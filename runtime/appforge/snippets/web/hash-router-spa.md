# Hash router for a no-build single-page app

## When to use
A static SPA (no server rewrites, works from file or GitHub Pages) with several views: `#/`, `#/items`, `#/item/42`.

## Files to change
- `router.mjs` (new) - paste the code below.
- `app.js` - `import { createRouter } from "./router.mjs"` and register routes.
- `index.html` - add `<main id="view"></main>`.

## Code
```javascript
// router.mjs - tiny hash router. Routes are [pattern, handler] with :params.
export function matchRoute(routes, hash) {
  const path = (hash || "").replace(/^#/, "") || "/";
  for (const [pattern, handler] of routes) {
    const names = [];
    const re = new RegExp(
      "^" + pattern.replace(/:([a-zA-Z]+)/g, (_, n) => { names.push(n); return "([^/]+)"; }) + "$"
    );
    const m = re.exec(path);
    if (m) {
      const params = Object.fromEntries(names.map((n, i) => [n, decodeURIComponent(m[i + 1])]));
      return { handler, params, path };
    }
  }
  return null;
}

export function createRouter(routes, onNotFound = () => {}) {
  const run = () => {
    const hit = matchRoute(routes, location.hash);
    if (hit) hit.handler(hit.params);
    else onNotFound(location.hash);
  };
  window.addEventListener("hashchange", run);
  run();
  return {
    go(path) { location.hash = path; },
    refresh: run,
  };
}
```

## Test idea
`node --test` on `matchRoute`: `matchRoute([["/item/:id", f]], "#/item/42").params.id === "42"`, and `matchRoute([], "#/x") === null`. Add the matching `router.test.mjs`.

## DEMANDS line example
`file: "router.mjs"` and `ui: "item"` after navigating to `#/item/1` in the browser.

## Pitfalls
- Hash routes do not need a server, which is why they suit static hosting. Use the History API only if you control rewrites.
- `decodeURIComponent` throws on malformed input; wrap it in try/catch for user-typed URLs.
- Call `run()` once at startup or the first view never renders.
