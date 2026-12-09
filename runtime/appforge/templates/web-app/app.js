// DOM wiring for __APP_NAME__. Keep logic in logic.mjs; this file only reads inputs and renders.
import {
  STORAGE_KEY, addItem, loadItems, newId, normalizeText, removeItem, saveItems, summarize, toggleItem,
} from "./logic.mjs";

const form = document.querySelector("#add-form");
const input = document.querySelector("#item-input");
const formError = document.querySelector("#form-error");
const list = document.querySelector("#item-list");
const counter = document.querySelector("#counter");
const emptyState = document.querySelector("#empty-state");
const themeToggle = document.querySelector("#theme-toggle");

const THEME_KEY = STORAGE_KEY + ".theme";
let items = loadItems(window.localStorage, STORAGE_KEY);

function persist() {
  saveItems(window.localStorage, STORAGE_KEY, items);
}

function renderItem(item) {
  const li = document.createElement("li");
  li.className = item.done ? "item done" : "item";

  const label = document.createElement("label");
  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = item.done;
  box.addEventListener("change", () => {
    items = toggleItem(items, item.id);
    persist();
    render();
  });
  const text = document.createElement("span");
  text.className = "item-text";
  text.textContent = item.text;
  label.append(box, text);

  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "ghost danger";
  remove.textContent = "Remove";
  remove.setAttribute("aria-label", `Remove ${item.text}`);
  remove.addEventListener("click", () => {
    items = removeItem(items, item.id);
    persist();
    render();
  });

  li.append(label, remove);
  return li;
}

function render() {
  list.replaceChildren(...items.map(renderItem));
  counter.textContent = summarize(items);
  emptyState.hidden = items.length > 0;
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = normalizeText(input.value);
  if (text === "") {
    formError.textContent = "Type something first.";
    formError.hidden = false;
    input.focus();
    return;
  }
  items = addItem(items, text, newId());
  persist();
  input.value = "";
  formError.hidden = true;
  render();
  input.focus();
});

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
}

try {
  const saved = window.localStorage.getItem(THEME_KEY);
  if (saved === "dark" || saved === "light") applyTheme(saved);
} catch {
  // Storage blocked: keep the system theme.
}

themeToggle.addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(next);
  try {
    window.localStorage.setItem(THEME_KEY, next);
  } catch {
    // Not persisted; theme still switches for this visit.
  }
});

render();
