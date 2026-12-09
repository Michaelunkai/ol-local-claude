# __APP_NAME__

Android app whose whole UI is a web app. The web files in `app/src/main/assets/www/` are shown
full-screen by `MainActivity` (a WebView). Build with `gradlew.bat assembleDebug`.

## Layout
- `app/src/main/assets/www/index.html` - screen layout (one `<h1>` with the app title)
- `app/src/main/assets/www/style.css` - touch-friendly styles (buttons at least 48px)
- `app/src/main/assets/www/app.js` - DOM wiring and rendering only
- `app/src/main/assets/www/logic.mjs` - pure data logic (no DOM)
- `app/src/main/assets/www/logic.test.mjs` - `node --test` tests for logic.mjs
- `app/src/test/java/.../WebAppTest.java` - JUnit checks on the web files
- `app/src/main/java/.../MainActivity.java` - WebView host (rarely needs changes)

Data is saved in localStorage. No external CDN or network calls: the app must work offline.

## How to extend
1. Add a screen or control: edit `index.html` (give it an `id`), style it in `style.css`.
2. Add behaviour: put pure functions in `logic.mjs`, export them, and add a test in `logic.test.mjs`.
3. Wire it in `app.js`: read the control, call the logic function, save, re-render.
4. Run `node --test src/main/assets/www/logic.test.mjs` from `app/`, then `appforge verify <dir>`.
5. Add a line to DEMANDS.md for every thing the user asked for, then `appforge install <dir>`.
