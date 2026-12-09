// UI wiring only. Put logic in logic.mjs and tests in logic.test.mjs.
import { addItem, removeItem, countLabel, loadItems } from './logic.mjs';

const STORAGE_KEY = 'items-v1';
const form = document.getElementById('add-form');
const input = document.getElementById('item-input');
const list = document.getElementById('item-list');
const count = document.getElementById('count');
const empty = document.getElementById('empty');

let items = loadItems(localStorage.getItem(STORAGE_KEY));

function save() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
}

function render() {
  list.textContent = '';
  for (const item of items) {
    const li = document.createElement('li');
    const label = document.createElement('span');
    label.textContent = item.text;
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'remove';
    remove.dataset.id = item.id;
    remove.textContent = 'Remove';
    li.append(label, remove);
    list.append(li);
  }
  count.textContent = countLabel(items.length);
  empty.hidden = items.length > 0;
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  const next = addItem(items, input.value);
  if (next.length === items.length) {
    input.focus();
    return;
  }
  items = next;
  save();
  render();
  input.value = '';
  input.focus();
});

list.addEventListener('click', (event) => {
  const id = event.target.dataset?.id;
  if (!id) return;
  items = removeItem(items, id);
  save();
  render();
});

render();
