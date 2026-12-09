# __APP_NAME__

A static, offline web app: plain HTML, CSS and JavaScript (ES modules). No build step, no CDN, no network.
Open `index.html` in a browser. Items are saved in this browser's localStorage.

## Files

- `index.html` - page structure and every visible label. Keep it in sync with the features.
- `style.css` - layout, colors, dark/light theme, responsive rules.
- `app.js` - DOM wiring only: reads inputs, calls logic.mjs, renders the list.
- `logic.mjs` - pure functions (add, toggle, remove, summarize) and storage helpers.
- `logic.test.mjs` - node:test unit tests for logic.mjs.
- `manifest.webmanifest`, `icon.svg` - install metadata and icon.

## Run the tests

    node --test

## How to extend

1. Put the new behaviour in `logic.mjs` as a pure function (no DOM access).
2. Add a test for it in `logic.test.mjs` and run `node --test`.
3. Wire it in `app.js`: read the input, call the function, call `persist()` and `render()`.
4. Show it in `index.html` (a heading, label or button with real words) so the user can see it.
5. Keep everything offline: no `https://` links, no external fonts or scripts.
