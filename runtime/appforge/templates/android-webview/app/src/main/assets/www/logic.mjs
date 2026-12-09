// Pure logic for the app. No DOM here, so node --test can check it (see logic.test.mjs).

export function newId(now = Date.now(), rand = Math.random) {
  return now.toString(36) + '-' + rand().toString(36).slice(2, 8);
}

// Returns a NEW array with the trimmed text appended. Empty text returns an equal-length copy.
export function addItem(items, text, id = newId()) {
  const clean = String(text ?? '').trim();
  if (clean === '') return items.slice();
  return [...items, { id, text: clean }];
}

// Returns a NEW array without the item that has this id.
export function removeItem(items, id) {
  return items.filter((item) => item.id !== id);
}

export function countLabel(n) {
  return n === 1 ? '1 item' : `${n} items`;
}

// Parses the saved JSON string. Bad or missing data gives an empty list, never a crash.
export function loadItems(raw) {
  try {
    const value = JSON.parse(raw);
    if (!Array.isArray(value)) return [];
    return value.filter((x) => x && typeof x.id === 'string' && typeof x.text === 'string');
  } catch {
    return [];
  }
}
