// __APP_NAME__: DOM + canvas + input only. All rules live in game/logic.mjs (tested).
import * as L from "./game/logic.mjs";

const KEY = "__APP_SLUG__.best";
const STEP = 1 / 60;                       // fixed timestep, seconds
const ROW_COLORS = ["#ef476f", "#ffd166", "#06d6a0", "#118ab2", "#9b5de5", "#f78c6b", "#4cc9f0"];

const canvas = document.getElementById("game");
const ctx = canvas.getContext("2d");
const ui = {
  score: document.getElementById("score"),
  lives: document.getElementById("lives"),
  level: document.getElementById("level"),
  best: document.getElementById("best"),
  overlay: document.getElementById("overlay"),
  title: document.getElementById("overlay-title"),
  text: document.getElementById("overlay-text"),
};

function loadBest() {
  try { return Number(localStorage.getItem(KEY)) || 0; } catch (e) { return 0; }
}
function saveBest(v) {
  try { localStorage.setItem(KEY, String(v)); } catch (e) { /* storage blocked: keep playing */ }
}

let state = L.createState(1, 0, L.START_LIVES, loadBest());
let started = false;
let paused = false;
let launchRequest = false;
let moveLeft = false;
let moveRight = false;
let pointerX = null;
let acc = 0;
let lastTs = 0;

// Hi-dpi: backing store = CSS size x devicePixelRatio; drawing uses logical 480x640 units.
function fitCanvas() {
  const cssW = canvas.clientWidth || L.W;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(cssW * dpr);
  canvas.height = Math.round(cssW * (L.H / L.W) * dpr);
  ctx.setTransform(canvas.width / L.W, 0, 0, canvas.height / L.H, 0, 0);
  draw();
}

function updateHud() {
  ui.score.textContent = String(state.score);
  ui.lives.textContent = String(state.lives);
  ui.level.textContent = String(state.level);
  ui.best.textContent = String(state.best);
}

function showOverlay(title, text) {
  ui.title.textContent = title;
  ui.text.textContent = text;
  ui.overlay.hidden = false;
}

function refreshOverlay() {
  if (!started) showOverlay("Ready?", "Tap or press Space to start. Arrows, A/D or drag to move.");
  else if (paused) showOverlay("Paused", "Tap or press Space to resume.");
  else if (state.status === "gameover") showOverlay("Game over", `Score ${state.score}. Tap or press Space to play again.`);
  else if (state.status === "levelclear") showOverlay(`Level ${state.level} cleared`, "Tap or press Space for the next level.");
  else ui.overlay.hidden = true;
}

function start() {
  if (state.status === "gameover") state = L.createState(1, 0, L.START_LIVES, state.best);
  started = true;
  paused = false;
  launchRequest = true;
  refreshOverlay();
  updateHud();
}

function setPaused(p) {
  if (!started || state.status === "gameover") return;
  paused = p;
  refreshOverlay();
}

// One tap / Space press: start, resume, or launch the ball.
function action() {
  if (!started || state.status === "gameover") { start(); return; }
  if (paused) { setPaused(false); return; }
  launchRequest = true;
}

function tick(dt) {
  if (state.status === "levelclear") {
    if (launchRequest) {
      launchRequest = false;
      state = L.nextLevel(state);
      refreshOverlay();
    }
  } else {
    const input = {
      dir: (moveRight ? 1 : 0) - (moveLeft ? 1 : 0),
      targetX: pointerX,
      launch: launchRequest,
    };
    launchRequest = false;
    const before = state.status;
    state = L.step(state, dt, input);
    if (state.status !== before) {
      if (state.status === "gameover") saveBest(state.best);
      if (state.status === "levelclear") saveBest(state.best);
      refreshOverlay();
    }
  }
  updateHud();
}

function rect(x, y, w, h) {
  ctx.beginPath();
  ctx.rect(x, y, w, h);
  ctx.fill();
}

function draw() {
  ctx.fillStyle = "#0b0e1a";
  ctx.fillRect(0, 0, L.W, L.H);
  for (const b of state.bricks) {
    if (!b.alive) continue;
    ctx.fillStyle = ROW_COLORS[b.row % ROW_COLORS.length];
    rect(b.x, b.y, b.w, b.h);
  }
  ctx.fillStyle = "#e8ecf8";
  rect(state.paddle.x, state.paddle.y, state.paddle.w, state.paddle.h);
  ctx.fillStyle = "#ffd166";
  ctx.beginPath();
  ctx.arc(state.ball.x, state.ball.y, state.ball.r, 0, Math.PI * 2);
  ctx.fill();
}

function frame(ts) {
  if (!lastTs) lastTs = ts;
  const dt = Math.min((ts - lastTs) / 1000, 0.25);
  lastTs = ts;
  if (started && !paused) {
    acc += dt;
    while (acc >= STEP) {
      tick(STEP);
      acc -= STEP;
    }
  }
  draw();
  requestAnimationFrame(frame);
}

// Keyboard
window.addEventListener("keydown", (e) => {
  if (e.code === "ArrowLeft" || e.code === "KeyA") { moveLeft = true; e.preventDefault(); }
  else if (e.code === "ArrowRight" || e.code === "KeyD") { moveRight = true; e.preventDefault(); }
  else if (e.code === "Space") { e.preventDefault(); if (!e.repeat) action(); }
  else if (e.code === "KeyP" || e.code === "Escape") { if (started) setPaused(!paused); }
});
window.addEventListener("keyup", (e) => {
  if (e.code === "ArrowLeft" || e.code === "KeyA") moveLeft = false;
  if (e.code === "ArrowRight" || e.code === "KeyD") moveRight = false;
});

// Pointer and touch (mouse, pen and finger all use pointer events)
function toLogicX(e) {
  const r = canvas.getBoundingClientRect();
  return ((e.clientX - r.left) / r.width) * L.W;
}
canvas.addEventListener("pointerdown", (e) => { pointerX = toLogicX(e); action(); });
canvas.addEventListener("pointermove", (e) => { pointerX = toLogicX(e); });
ui.overlay.addEventListener("pointerdown", () => action());

// Pause when the window loses focus or the tab is hidden.
window.addEventListener("blur", () => setPaused(true));
document.addEventListener("visibilitychange", () => { if (document.hidden) setPaused(true); });
window.addEventListener("resize", fitCanvas);

function snapshot() {
  return {
    status: state.status,
    score: state.score,
    lives: state.lives,
    level: state.level,
    best: state.best,
    started,
    paused,
    bricksAlive: state.bricks.filter((b) => b.alive).length,
    ballX: Math.round(state.ball.x),
    ballY: Math.round(state.ball.y),
  };
}

// Test hook for automated checks (headless smoke, node/Playwright). Do not remove.
window.__game = {
  start() { start(); return snapshot(); },
  step(n = 1) {
    for (let i = 0; i < n; i++) tick(STEP);
    draw();
    return snapshot();
  },
  pause() { setPaused(true); return snapshot(); },
  get state() { return snapshot(); },
};

fitCanvas();
updateHud();
refreshOverlay();
requestAnimationFrame(frame);
