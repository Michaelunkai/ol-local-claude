// Renderer: reads inputs, calls logic.mjs, saves through window.api (preload), draws the list.
import { addItem, toggleItem, removeItem, summary, sanitizeItems, normalizeText } from './logic.mjs';

const state = { items: [] };
const $ = (id) => document.getElementById(id);
const form = $('add-form');
const input = $('new-item');
const list = $('list');
const counter = $('counter');
const empty = $('empty');
const message = $('message');

function showMessage(text, isError = false) {
  message.textContent = text;
  message.className = isError ? 'message error' : 'message';
}

function render() {
  list.replaceChildren(...state.items.map((item) => {
    const li = document.createElement('li');
    li.className = item.done ? 'item done' : 'item';

    const box = document.createElement('input');
    box.type = 'checkbox';
    box.checked = item.done;
    box.setAttribute('aria-label', `Mark "${item.text}" as done`);
    box.addEventListener('change', () => persist(toggleItem(state.items, item.id)));

    const label = document.createElement('span');
    label.className = 'item-text';
    label.textContent = item.text;

    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'ghost';
    remove.textContent = 'Remove';
    remove.setAttribute('aria-label', `Remove ${item.text}`);
    remove.addEventListener('click', () => persist(removeItem(state.items, item.id)));

    li.append(box, label, remove);
    return li;
  }));
  empty.hidden = state.items.length > 0;
  counter.textContent = summary(state.items);
}

async function persist(next) {
  state.items = next;
  render();
  try {
    await window.api.saveItems(next);
  } catch (err) {
    showMessage(`Could not save: ${err.message}`, true);
  }
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  const text = normalizeText(input.value);
  if (!text) {
    showMessage('Type something first.', true);
    input.focus();
    return;
  }
  input.value = '';
  showMessage(`Added "${text}".`);
  persist(addItem(state.items, text));
  input.focus();
});

async function start() {
  if (!window.api) {
    render();
    showMessage('Desktop bridge missing. Start the app with: npm start', true);
    return;
  }
  try {
    state.items = sanitizeItems(await window.api.loadItems());
  } catch (err) {
    showMessage(`Could not load saved items: ${err.message}`, true);
  }
  render();
  input.focus();
}

start();
