// Pure list logic + JSON file storage. No console output here (keeps it testable).
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';

export function emptyStore() {
  return { nextId: 1, items: [] };
}

export function readStore(file) {
  if (!existsSync(file)) return emptyStore();
  const raw = readFileSync(file, 'utf8').trim();
  if (!raw) return emptyStore();
  let data;
  try {
    data = JSON.parse(raw);
  } catch {
    throw new Error(`Data file is not valid JSON: ${file}. Fix or delete it.`);
  }
  if (!data || !Array.isArray(data.items)) {
    throw new Error(`Data file has no "items" array: ${file}`);
  }
  const maxId = data.items.reduce((m, i) => Math.max(m, i.id), 0);
  return { nextId: data.nextId ?? maxId + 1, items: data.items };
}

export function writeStore(file, store) {
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, JSON.stringify(store, null, 2) + '\n', 'utf8');
}

export function addItem(store, text) {
  const clean = String(text ?? '').trim();
  if (!clean) {
    throw new Error('Item text is required. Example: add milk');
  }
  const item = { id: store.nextId, text: clean, done: false };
  const next = { nextId: store.nextId + 1, items: [...store.items, item] };
  return { store: next, item };
}

export function markDone(store, id) {
  const n = Number(id);
  if (!Number.isInteger(n)) {
    throw new Error(`Invalid id "${id}". Use a number from: list`);
  }
  if (!store.items.some((i) => i.id === n)) {
    throw new Error(`No item with id ${n}. Run list to see ids.`);
  }
  const items = store.items.map((i) => (i.id === n ? { ...i, done: true } : i));
  return { store: { ...store, items }, item: items.find((i) => i.id === n) };
}

export function formatList(items) {
  if (items.length === 0) {
    return 'No items yet. Add one with: add <text>';
  }
  return items.map((i) => `${i.id}. [${i.done ? 'x' : ' '}] ${i.text}`).join('\n');
}
