// Run from the app/ folder:  node --test src/main/assets/www/logic.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addItem, removeItem, countLabel, loadItems } from './logic.mjs';

test('addItem appends trimmed text', () => {
  const items = addItem([], '  Milk  ', 'a1');
  assert.deepEqual(items, [{ id: 'a1', text: 'Milk' }]);
});

test('addItem ignores blank text and keeps the list', () => {
  const start = [{ id: 'a1', text: 'Milk' }];
  assert.deepEqual(addItem(start, '   ', 'b2'), start);
});

test('removeItem drops only the matching id', () => {
  const start = [{ id: 'a1', text: 'Milk' }, { id: 'b2', text: 'Eggs' }];
  assert.deepEqual(removeItem(start, 'a1'), [{ id: 'b2', text: 'Eggs' }]);
});

test('countLabel pluralizes', () => {
  assert.equal(countLabel(0), '0 items');
  assert.equal(countLabel(1), '1 item');
  assert.equal(countLabel(3), '3 items');
});

test('loadItems survives bad saved data', () => {
  assert.deepEqual(loadItems(null), []);
  assert.deepEqual(loadItems('not json'), []);
  assert.deepEqual(loadItems('[{"id":"x","text":"Ok"},{"bad":1}]'), [{ id: 'x', text: 'Ok' }]);
});
