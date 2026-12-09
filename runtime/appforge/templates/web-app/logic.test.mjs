import { test } from "node:test";
import assert from "node:assert/strict";
import {
  addItem, loadItems, normalizeText, removeItem, saveItems, summarize, toggleItem, STORAGE_KEY,
} from "./logic.mjs";

function memoryStorage() {
  const map = new Map();
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
  };
}

test("normalizeText trims, collapses spaces and rejects blank text", () => {
  assert.equal(normalizeText("  buy   milk \n"), "buy milk");
  assert.equal(normalizeText("   "), "");
  assert.equal(normalizeText(undefined), "");
});

test("addItem appends a trimmed, not-done item and ignores empty text", () => {
  const start = [];
  const one = addItem(start, "  Water the plants ", "a1");
  assert.deepEqual(one, [{ id: "a1", text: "Water the plants", done: false }]);
  assert.equal(addItem(one, "   ", "a2"), one, "empty text must return the same array");
  assert.equal(start.length, 0, "addItem must not mutate its input");
});

test("toggleItem flips done only for the matching id", () => {
  const items = [{ id: "x", text: "A", done: false }, { id: "y", text: "B", done: false }];
  const toggled = toggleItem(items, "x");
  assert.equal(toggled[0].done, true);
  assert.equal(toggled[1].done, false);
  assert.equal(items[0].done, false, "toggleItem must not mutate its input");
});

test("removeItem drops only the matching id", () => {
  const items = [{ id: "x", text: "A", done: false }, { id: "y", text: "B", done: true }];
  assert.deepEqual(removeItem(items, "x").map((i) => i.id), ["y"]);
});

test("summarize reports the count and how many are done", () => {
  assert.equal(summarize([]), "0 items");
  assert.equal(summarize([{ id: "1", text: "A", done: false }]), "1 item, 0 done");
  assert.equal(
    summarize([{ id: "1", text: "A", done: true }, { id: "2", text: "B", done: false }]),
    "2 items, 1 done",
  );
});

test("saveItems and loadItems round-trip through storage", () => {
  const storage = memoryStorage();
  const items = addItem([], "Call mum", "k1");
  assert.equal(saveItems(storage, STORAGE_KEY, items), true);
  assert.deepEqual(loadItems(storage, STORAGE_KEY), items);
});

test("loadItems tolerates corrupt or foreign data without throwing", () => {
  const storage = memoryStorage();
  storage.setItem(STORAGE_KEY, "{not json");
  assert.deepEqual(loadItems(storage, STORAGE_KEY), []);
  storage.setItem(STORAGE_KEY, JSON.stringify({ hello: 1 }));
  assert.deepEqual(loadItems(storage, STORAGE_KEY), []);
  storage.setItem(STORAGE_KEY, JSON.stringify([{ id: "ok", text: "Keep" }, { id: 5, text: "bad" }, null]));
  assert.deepEqual(loadItems(storage, STORAGE_KEY), [{ id: "ok", text: "Keep", done: false }]);
});
