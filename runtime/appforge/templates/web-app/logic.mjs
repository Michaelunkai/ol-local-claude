// Pure logic for __APP_NAME__. No DOM access here, so every function is unit tested in logic.test.mjs.

export const STORAGE_KEY = "__APP_SLUG__.items.v1";
export const MAX_LENGTH = 200;

// Trim, collapse whitespace, cap length. Empty string means "nothing to add".
export function normalizeText(text) {
  return String(text ?? "").replace(/\s+/g, " ").trim().slice(0, MAX_LENGTH);
}

export function newId() {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

// Returns a NEW array. Empty text returns the same array unchanged.
export function addItem(items, text, id) {
  const clean = normalizeText(text);
  if (clean === "") return items;
  return [...items, { id: String(id), text: clean, done: false }];
}

export function toggleItem(items, id) {
  return items.map((item) => (item.id === id ? { ...item, done: !item.done } : item));
}

export function removeItem(items, id) {
  return items.filter((item) => item.id !== id);
}

export function summarize(items) {
  const total = items.length;
  if (total === 0) return "0 items";
  const done = items.filter((item) => item.done).length;
  return `${total} ${total === 1 ? "item" : "items"}, ${done} done`;
}

function isStoredItem(x) {
  return x !== null && typeof x === "object" && typeof x.id === "string" &&
    typeof x.text === "string" && normalizeText(x.text) !== "";
}

// Storage is any object with getItem/setItem (window.localStorage in the browser).
// Corrupt or foreign data never throws: it just loads as an empty list.
export function loadItems(storage, key = STORAGE_KEY) {
  try {
    const raw = storage.getItem(key);
    if (!raw) return [];
    const data = JSON.parse(raw);
    if (!Array.isArray(data)) return [];
    return data.filter(isStoredItem).map((item) => ({
      id: item.id,
      text: normalizeText(item.text),
      done: item.done === true,
    }));
  } catch {
    return [];
  }
}

export function saveItems(storage, key, items) {
  try {
    storage.setItem(key, JSON.stringify(items));
    return true;
  } catch {
    return false;
  }
}
