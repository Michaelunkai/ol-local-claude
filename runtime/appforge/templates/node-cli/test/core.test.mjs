import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { addItem, emptyStore, formatList, markDone, readStore, writeStore } from '../src/core.mjs';

test('addItem assigns increasing ids and trims text', () => {
  const r1 = addItem(emptyStore(), '  milk  ');
  assert.equal(r1.item.id, 1);
  assert.equal(r1.item.text, 'milk');
  assert.equal(r1.item.done, false);
  const r2 = addItem(r1.store, 'eggs');
  assert.equal(r2.item.id, 2);
  assert.equal(r2.store.items.length, 2);
});

test('addItem rejects empty text', () => {
  assert.throws(() => addItem(emptyStore(), '   '), /Item text is required/);
});

test('markDone flips the item and rejects unknown ids', () => {
  const { store } = addItem(emptyStore(), 'bread');
  const r = markDone(store, '1');
  assert.equal(r.item.done, true);
  assert.throws(() => markDone(store, 99), /No item with id 99/);
  assert.throws(() => markDone(store, 'abc'), /Invalid id/);
});

test('formatList shows empty message and checkboxes', () => {
  assert.match(formatList([]), /No items yet/);
  const out = formatList([{ id: 1, text: 'a', done: true }, { id: 2, text: 'b', done: false }]);
  assert.equal(out, '1. [x] a\n2. [ ] b');
});

test('writeStore and readStore round-trip through a file', () => {
  const file = join(mkdtempSync(join(tmpdir(), 'core-')), 'data.json');
  const { store } = addItem(emptyStore(), 'tea');
  writeStore(file, store);
  assert.deepEqual(readStore(file).items, store.items);
  writeFileSync(file, '{broken', 'utf8');
  assert.throws(() => readStore(file), /not valid JSON/);
});
