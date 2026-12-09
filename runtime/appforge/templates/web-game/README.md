# __APP_NAME__

A small offline HTML5 canvas game (breakout style). Vanilla JavaScript, no build step, no network.
Controls: Arrow keys or A/D, mouse or touch drag to move, Space or tap to launch, P or Esc to pause.
The game pauses when the window loses focus. High score is kept in localStorage.

## Files
- `index.html`   layout, HUD labels (Score, Lives, Level, Best), canvas, overlay
- `style.css`    look, dark/light, responsive canvas
- `game.js`      DOM, canvas drawing, input, fixed-timestep loop, `window.__game` test hook
- `game/logic.mjs`       pure rules: bricks, paddle, ball, collisions, scoring, levels (no DOM)
- `game/logic.test.mjs`  node:test tests for the rules

## Usage
Open `index.html` in a browser, or run `appforge verify` / `appforge install` on this folder.
Run tests: `node --test game/logic.test.mjs`

## How to extend
1. Add a rule as a pure function in `game/logic.mjs` (no DOM, no Math.random).
2. Add a node:test case in `game/logic.test.mjs` and run `node --test game/logic.test.mjs`.
3. Call it from `step()` in `logic.mjs`, or from `tick()` in `game.js` when it needs input.
4. Show new HUD values in `index.html` with a visible label, and update them in `updateHud()`.
5. Ship to Android: copy the folder into the android-webview app's `assets/www` and load it through
   WebViewAssetLoader (module scripts do not load from file:// in WebView).
