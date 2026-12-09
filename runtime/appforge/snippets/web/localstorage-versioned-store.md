# localStorage store with schema versioning and migration

## When to use
Saving app data in the browser where a later release changes the shape of the data. Each save stores a version number; each load runs migrations up to the current version.

## Files to change
- `store.mjs` (new) - paste the code below. Keep `STORAGE_KEY` and `SCHEMA_VERSION` in one place.
- `logic.mjs` - `loadItems`/`saveItems` already exist in the web-app template; swap their bodies for these calls.

## Code
```javascript
// store.mjs - versioned localStorage wrapper with migrations.
export const STORAGE_KEY = "myapp.store";
export const SCHEMA_VERSION = 2;

// Each migration upgrades data from version N to N+1. Never edit a shipped migration.
const MIGRATIONS = {
  // v1 stored plain strings; v2 stores { id, text, done }.
  1: (data) => ({
    version: 2,
    items: (data.items || []).map((text, i) => ({ id: String(i), text: String(text), done: false })),
  }),
};

export function migrate(raw) {
  let data = raw && typeof raw === "object" ? raw : { version: 1, items: [] };
  let version = Number.isInteger(data.version) ? data.version : 1;
  while (version < SCHEMA_VERSION) {
    const step = MIGRATIONS[version];
    if (!step) break;
    data = step(data);
    version = data.version;
  }
  return { version: SCHEMA_VERSION, items: Array.isArray(data.items) ? data.items : [] };
}

export function loadStore(storage = globalThis.localStorage) {
  try {
    const text = storage.getItem(STORAGE_KEY);
    return migrate(text ? JSON.parse(text) : null);
  } catch {
    // Corrupt JSON or blocked storage: start fresh rather than crash the page.
    return migrate(null);
  }
}

export function saveStore(store, storage = globalThis.localStorage) {
  const payload = { version: SCHEMA_VERSION, items: store.items };
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(payload));
    return true;
  } catch {
    return false; // quota exceeded or private mode
  }
}
```

## Test idea
Use an in-memory fake: `const m = new Map(); const s = { getItem: k => m.get(k) ?? null, setItem: (k, v) => m.set(k, v) };`. Save `{ items: ["a"] }` as v1 by writing `{"items":["a"]}` then `loadStore(s).items[0].text === "a"`. Write `"{bad"` and expect `items` to be `[]`.

## DEMANDS line example
`run: "node --test store.test.mjs"` => `"# fail 0"`.

## Pitfalls
- `JSON.parse` on a corrupt value throws; the `try/catch` is required.
- Storage quota is about 5 MB per origin. Return `false` and tell the user instead of silently losing data.
- Bump `SCHEMA_VERSION` and add a migration in the same commit that changes the shape.
