# __APP_NAME__

A React 19 + TypeScript + Vite app. Task list with add, check off, remove, filter and a counter,
plus a second view (About) switched by simple state routing.

## Commands

    npm install        # once
    npm run dev        # dev server with hot reload
    npm test           # vitest unit + component tests
    npm run build      # type check + production build into dist/index.html

`dist/index.html` works by double-click (file://) because `vite.config.ts` sets `base: './'`.

## Layout

    src/logic.ts        pure functions (addTask, toggleTask, removeTask, filterTasks, countOpen)
    src/logic.test.ts   unit tests for logic.ts
    src/App.tsx         UI: views, form, filter buttons, task list (state lives here)
    src/App.test.tsx    component tests (render + click, assert visible text)
    src/main.tsx        mounts <App/> into #root
    src/styles.css      light/dark styling

## How to extend

1. Add the rule as a pure function in `src/logic.ts`, with a test in `src/logic.test.ts`.
2. Wire it in `src/App.tsx`: read input, call the function with `setTasks((prev) => ...)`, render.
3. Add a visible label or heading, and an assertion in `src/App.test.tsx`.
4. Add a view: extend the `View` type, add a button in `<nav>`, and add a branch in the view switch.

Rules: no CDN links, no external scripts or fonts, no placeholder text, every list has an empty state.
