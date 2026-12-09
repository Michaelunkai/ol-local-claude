# Dark mode toggle with saved preference

## When to use
A switch in the header that flips between light and dark, remembers the choice, and follows the OS setting until the user picks one.

## Files to change
- `theme.mjs` (new) - paste the code below.
- `style.css` - define colours under `:root` and `[data-theme="dark"]`.
- `app.js` - call `initTheme(document.querySelector("#theme-toggle"))` at startup.

## Code
```javascript
// theme.mjs - applies data-theme on <html>; saved choice wins over the OS setting.
const KEY = "myapp.theme";

export function currentTheme(storage = globalThis.localStorage, mq = globalThis.matchMedia?.("(prefers-color-scheme: dark)")) {
  const saved = storage.getItem(KEY);
  if (saved === "light" || saved === "dark") return saved;
  return mq && mq.matches ? "dark" : "light";
}

export function applyTheme(theme, root = document.documentElement) {
  root.dataset.theme = theme;
  root.style.colorScheme = theme;
}

export function initTheme(button, storage = globalThis.localStorage) {
  const start = currentTheme(storage);
  applyTheme(start);
  button.setAttribute("aria-pressed", String(start === "dark"));
  button.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    storage.setItem(KEY, next);
    applyTheme(next);
    button.setAttribute("aria-pressed", String(next === "dark"));
  });
}
```

## Test idea
With a fake storage `{getItem: () => "dark"}` and no matchMedia, `currentTheme(fake)` returns `"dark"`. With empty storage and `{ matches: true }` as mq it returns `"dark"`.

## DEMANDS line example
`ui: "Dark mode"` (toggle label) and a screenshot showing dark background after clicking.

## Pitfalls
- Set the theme before first paint (put a tiny inline script in `<head>`) or users see a flash of light theme.
- Use `colorScheme` so native form controls and scrollbars match.
- Use `aria-pressed` on a toggle button, not a changing label only.
