import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addItem, toggleItem, removeItem, countDone, summary, sanitizeItems, normalizeText } from './logic.mjs';

test('addItem trims text, assigns ids and ignores blank input', () => {
  let items = addItem([], '  Milk   bread ');
  assert.deepEqual(items, [{ id: 1, text: 'Milk bread', done: false }]);
  items = addItem(items, '   ');
  assert.equal(items.length, 1);
  items = addItem(items, 'Eggs');
  assert.equal(items[1].id, 2);
});

test('toggleItem flips done only for the matching id', () => {
  const items = addItem(addItem([], 'A'), 'B');
  const next = toggleItem(items, 2);
  assert.equal(next[0].done, false);
  assert.equal(next[1].done, true);
  assert.equal(countDone(next), 1);
});

test('removeItem drops the matching item and summary reports counts', () => {
  const items = addItem(addItem([], 'A'), 'B');
  const next = removeItem(items, 1);
  assert.deepEqual(next.map((i) => i.text), ['B']);
  assert.equal(summary(next), '1 items - 0 done');
});

test('sanitizeItems keeps only valid items and normalizes text', () => {
  const dirty = [{ id: 3, text: ' ok  ', done: true }, { id: 'x', text: 'bad' }, null, { id: 4, text: '  ' }];
  assert.deepEqual(sanitizeItems(dirty), [{ id: 3, text: 'ok', done: true }]);
  assert.deepEqual(sanitizeItems('not an array'), []);
  assert.equal(normalizeText(null), '');
});
