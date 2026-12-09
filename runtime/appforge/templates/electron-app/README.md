# __APP_NAME__

Windows desktop app built with Electron. The UI is plain HTML/CSS/JS in a native window.
The page never touches Node: it talks to the main process through `window.api` (preload.js).

## Files
- `main.js` - main process: creates the window, reads/writes `items.json` in the user data folder.
- `preload.js` - exposes `window.api.loadItems()` and `window.api.saveItems(items)` via contextBridge.
- `index.html`, `style.css`, `app.js` - the window: inputs, buttons, list rendering.
- `logic.mjs` - pure rules (add, toggle, remove, summary, sanitize). Unit tested.
- `logic.test.mjs` - node:test tests.

## Run
    npm install
    npm start        (opens the window)
    npm test         (runs logic.test.mjs)

## How to extend
1. Add a pure function to `logic.mjs` and a test in `logic.test.mjs` first.
2. Wire it in `app.js`: read the input, call the function, then `persist(next)`.
3. New data on disk: add an `ipcMain.handle` in `main.js` and expose it in `preload.js`.
4. Keep `contextIsolation: true`, `nodeIntegration: false`. Never add `nodeIntegration: true`.
5. Run `appforge verify <dir>` until PASS, then `appforge install <dir>`.
