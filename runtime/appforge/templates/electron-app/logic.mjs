// Pure rules for the item list. No DOM, no Electron: unit tested in logic.test.mjs.

export function normalizeText(text) {
  return String(text ?? '').trim().replace(/\s+/g, ' ');
}

export function nextId(items) {
  return items.reduce((max, it) => Math.max(max, Number(it.id) || 0), 0) + 1;
}

export function addItem(items, text) {
  const clean = normalizeText(text);
  if (!clean) return items;
  return [...items, { id: nextId(items), text: clean, done: false }];
}

export function toggleItem(items, id) {
  return items.map((it) => (it.id === id ? { ...it, done: !it.done } : it));
}

export function removeItem(items, id) {
  return items.filter((it) => it.id !== id);
}

export function countDone(items) {
  return items.filter((it) => it.done).length;
}

export function summary(items) {
  return `${items.length} items - ${countDone(items)} done`;
}

// Clean whatever came back from disk: keep only well-formed items.
export function sanitizeItems(data) {
  if (!Array.isArray(data)) return [];
  return data
    .filter((it) => it && typeof it.text === 'string' && typeof it.id === 'number')
    .map((it) => ({ id: it.id, text: normalizeText(it.text), done: it.done === true }))
    .filter((it) => it.text.length > 0);
}
