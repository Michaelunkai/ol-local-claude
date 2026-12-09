# Keyboard shortcuts that ignore typing fields

## When to use
Single-key or Ctrl-key shortcuts (N for new, / for search, Ctrl+S save, Alt+Up/Down to move a row) that must not fire while the user is typing in an input.

## Files to change
- `shortcuts.mjs` (new) - paste the code below.
- `app.js` - `bindShortcuts({ "n": newItem, "/": focusSearch, "ctrl+s": save })`.

## Code
```javascript
// shortcuts.mjs - map "key" or "ctrl+key" to handlers; skips text fields unless allowed.
const TYPING = /^(INPUT|TEXTAREA|SELECT)$/;

export function comboOf(e) {
  const parts = [];
  if (e.ctrlKey || e.metaKey) parts.push("ctrl");
  if (e.altKey) parts.push("alt");
  if (e.shiftKey && e.key.length > 1) parts.push("shift");
  parts.push(e.key.toLowerCase());
  return parts.join("+");
}

export function bindShortcuts(map, { target = document, allowInFields = new Set(["ctrl+s"]) } = {}) {
  const handler = (e) => {
    const combo = comboOf(e);
    const fn = map[combo];
    if (!fn) return;
    const inField = TYPING.test(e.target?.tagName || "") || e.target?.isContentEditable;
    if (inField && !allowInFields.has(combo)) return;
    e.preventDefault();
    fn(e);
  };
  target.addEventListener("keydown", handler);
  return () => target.removeEventListener("keydown", handler);
}
```

## Test idea
`comboOf({ctrlKey:true,key:"S"})` must be `"ctrl+s"`. In jsdom or a browser: focus an `<input>`, press `n`, and confirm the handler did not run; press `ctrl+s` and confirm it did.

## DEMANDS line example
`ui: "Press / to search"` shown in the help text, and manual check that `/` focuses the search box.

## Pitfalls
- Always skip plain-letter shortcuts inside inputs, or users cannot type their own names.
- Call `preventDefault` only when a shortcut matched; otherwise you break browser shortcuts such as Ctrl+R.
- Show the shortcut list in the UI or a `?` dialog; hidden shortcuts go unused.
