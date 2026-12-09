# fetch with timeout, cache, and offline fallback

## When to use
Load JSON from an API. When the request fails or the device is offline, show the last good copy and say it is stale.

## Files to change
- `data.mjs` (new) - paste the code below.
- `app.js` - call `loadData(url)` and render `result.data`; show `result.stale` as a notice.

## Code
```javascript
// data.mjs - fetch with timeout; falls back to the last cached response.
const CACHE_PREFIX = "cache:";

export async function fetchWithTimeout(url, ms = 5000, fetchImpl = globalThis.fetch) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), ms);
  try {
    const res = await fetchImpl(url, { signal: controller.signal, headers: { accept: "application/json" } });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

export async function loadData(url, storage = globalThis.localStorage, fetchImpl = globalThis.fetch) {
  const key = CACHE_PREFIX + url;
  try {
    const data = await fetchWithTimeout(url, 5000, fetchImpl);
    storage.setItem(key, JSON.stringify({ at: Date.now(), data }));
    return { data, stale: false, error: null };
  } catch (err) {
    const cached = storage.getItem(key);
    if (cached) {
      const { at, data } = JSON.parse(cached);
      return { data, stale: true, savedAt: at, error: String(err.message || err) };
    }
    return { data: null, stale: false, error: String(err.message || err) };
  }
}
```

## Test idea
Pass a fake `fetchImpl` that rejects, and a fake storage with a prior entry. `await loadData("/x", s, failing)` must return `stale: true` and the cached data. With no cache it must return `data: null`.

## DEMANDS line example
`ui: "Showing saved data"` after turning the network off in DevTools.

## Pitfalls
- `fetch` does not reject on HTTP 404/500; check `res.ok` yourself (done above).
- Abort controllers need the timer cleared in `finally`, or a late abort fires on a resolved request.
- Guard `JSON.parse` of cached text with try/catch if the cache can be edited by hand.
