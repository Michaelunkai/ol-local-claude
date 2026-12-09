// Pure game rules for __APP_NAME__ (breakout style). No DOM, no canvas, no Math.random:
// every function is deterministic so node:test can check it. game.js only draws and reads input.

export const W = 480;
export const H = 640;
export const COLS = 8;
export const BRICK_H = 18;
export const BRICK_GAP = 4;
export const BRICK_TOP = 60;
export const PADDLE_W = 90;
export const PADDLE_H = 12;
export const PADDLE_Y = H - 40;
export const PADDLE_SPEED = 520;   // px per second, keyboard
export const BALL_R = 7;
export const START_LIVES = 3;

export function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

export function rowsForLevel(level) {
  return Math.min(2 + level, 7);
}

export function ballSpeed(level) {
  return Math.min(280 + 20 * (level - 1), 480);
}

export function scoreForBrick(level) {
  return 10 * level;
}

export function makeBricks(level) {
  const margin = 12;
  const bw = (W - margin * 2 - BRICK_GAP * (COLS - 1)) / COLS;
  const bricks = [];
  for (let row = 0; row < rowsForLevel(level); row++) {
    for (let col = 0; col < COLS; col++) {
      bricks.push({
        x: margin + col * (bw + BRICK_GAP),
        y: BRICK_TOP + row * (BRICK_H + BRICK_GAP),
        w: bw,
        h: BRICK_H,
        row,
        alive: true,
      });
    }
  }
  return bricks;
}

export function makePaddle() {
  return { x: (W - PADDLE_W) / 2, y: PADDLE_Y, w: PADDLE_W, h: PADDLE_H };
}

export function serveBall(paddle) {
  return { x: paddle.x + paddle.w / 2, y: paddle.y - BALL_R - 1, vx: 0, vy: 0, r: BALL_R };
}

export function createState(level = 1, score = 0, lives = START_LIVES, best = 0) {
  const paddle = makePaddle();
  return {
    status: "ready",          // ready | playing | levelclear | gameover
    level,
    score,
    lives,
    best,
    paddle,
    ball: serveBall(paddle),
    bricks: makeBricks(level),
  };
}

// dir: -1 left, 0 none, 1 right (keyboard). targetX: logical x of the pointer or null.
export function movePaddle(paddle, dir = 0, dt = 0, targetX = null) {
  let x = paddle.x;
  if (targetX !== null && targetX !== undefined) x = targetX - paddle.w / 2;
  else x += dir * PADDLE_SPEED * dt;
  return { ...paddle, x: clamp(x, 0, W - paddle.w) };
}

export function launch(state) {
  const speed = ballSpeed(state.level);
  const vx = speed * 0.35;
  const vy = -Math.sqrt(speed * speed - vx * vx);
  return { ...state, status: "playing", ball: { ...state.ball, vx, vy } };
}

export function bounceWalls(ball) {
  let { x, y, vx, vy } = ball;
  const r = ball.r;
  if (x - r < 0) { x = r; vx = Math.abs(vx); }
  if (x + r > W) { x = W - r; vx = -Math.abs(vx); }
  if (y - r < 0) { y = r; vy = Math.abs(vy); }
  return { ...ball, x, y, vx, vy };
}

function circleHitsRect(cx, cy, r, rx, ry, rw, rh) {
  const nx = clamp(cx, rx, rx + rw);
  const ny = clamp(cy, ry, ry + rh);
  const dx = cx - nx;
  const dy = cy - ny;
  return dx * dx + dy * dy <= r * r;
}

// Only a ball moving down can bounce off the paddle. Hit position sets the angle.
export function bouncePaddle(ball, paddle) {
  if (ball.vy <= 0) return ball;
  if (!circleHitsRect(ball.x, ball.y, ball.r, paddle.x, paddle.y, paddle.w, paddle.h)) return ball;
  const offset = clamp((ball.x - (paddle.x + paddle.w / 2)) / (paddle.w / 2), -1, 1);
  const speed = Math.hypot(ball.vx, ball.vy);
  const vx = speed * offset * 0.9;
  const vy = -Math.sqrt(Math.max(speed * speed - vx * vx, speed * speed * 0.1));
  return { ...ball, y: paddle.y - ball.r, vx, vy };
}

// Removes at most one brick per call. Returns { ball, bricks, hit }.
export function bounceBrick(ball, bricks) {
  for (let i = 0; i < bricks.length; i++) {
    const b = bricks[i];
    if (!b.alive || !circleHitsRect(ball.x, ball.y, ball.r, b.x, b.y, b.w, b.h)) continue;
    const dx = ball.x - (b.x + b.w / 2);
    const dy = ball.y - (b.y + b.h / 2);
    const overlapX = b.w / 2 + ball.r - Math.abs(dx);
    const overlapY = b.h / 2 + ball.r - Math.abs(dy);
    const next = { ...ball };
    if (overlapX < overlapY) next.vx = (dx >= 0 ? 1 : -1) * Math.abs(ball.vx);
    else next.vy = (dy >= 0 ? 1 : -1) * Math.abs(ball.vy);
    const copy = bricks.slice();
    copy[i] = { ...b, alive: false };
    return { ball: next, bricks: copy, hit: true };
  }
  return { ball, bricks, hit: false };
}

export function isLevelCleared(bricks) {
  return bricks.every((b) => !b.alive);
}

export function updateBest(best, score) {
  return Math.max(best, score);
}

export function loseLife(state) {
  const lives = state.lives - 1;
  if (lives <= 0) return { ...state, lives: 0, status: "gameover" };
  return { ...state, lives, status: "ready", ball: serveBall(state.paddle) };
}

export function nextLevel(state) {
  return createState(state.level + 1, state.score, state.lives, state.best);
}

// One fixed step. input: { dir, targetX, launch }. Returns a new state object.
export function step(state, dt, input = {}) {
  if (state.status === "gameover" || state.status === "levelclear") return state;
  const paddle = movePaddle(state.paddle, input.dir || 0, dt, input.targetX ?? null);
  if (state.status === "ready") {
    const s = { ...state, paddle, ball: serveBall(paddle) };
    return input.launch ? launch(s) : s;
  }
  let ball = {
    ...state.ball,
    x: state.ball.x + state.ball.vx * dt,
    y: state.ball.y + state.ball.vy * dt,
  };
  ball = bounceWalls(ball);
  ball = bouncePaddle(ball, paddle);
  const br = bounceBrick(ball, state.bricks);
  ball = br.ball;
  const score = state.score + (br.hit ? scoreForBrick(state.level) : 0);
  const next = {
    ...state,
    paddle,
    ball,
    bricks: br.bricks,
    score,
    best: updateBest(state.best, score),
  };
  if (isLevelCleared(next.bricks)) return { ...next, status: "levelclear" };
  if (ball.y - ball.r > H) return loseLife(next);
  return next;
}
