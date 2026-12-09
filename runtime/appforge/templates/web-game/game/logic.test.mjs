import test from "node:test";
import assert from "node:assert/strict";
import * as L from "./logic.mjs";

test("level 1 has 24 bricks, more rows on later levels, capped at 7 rows", () => {
  assert.equal(L.makeBricks(1).length, 8 * 3);
  assert.equal(L.makeBricks(3).length, 8 * 5);
  assert.equal(L.makeBricks(10).length, 8 * 7);
  assert.ok(L.makeBricks(1).every((b) => b.alive));
});

test("ball bounces off left, right and top walls", () => {
  const left = L.bounceWalls({ x: 3, y: 100, vx: -50, vy: 10, r: 7 });
  assert.equal(left.x, 7);
  assert.ok(left.vx > 0);
  const right = L.bounceWalls({ x: L.W - 2, y: 100, vx: 50, vy: 10, r: 7 });
  assert.ok(right.vx < 0);
  const top = L.bounceWalls({ x: 100, y: 2, vx: 0, vy: -30, r: 7 });
  assert.ok(top.vy > 0);
});

test("paddle hit sends ball up; side of paddle sets horizontal direction", () => {
  const p = L.makePaddle();
  const centre = L.bouncePaddle({ x: p.x + p.w / 2, y: p.y - 3, vx: 0, vy: 200, r: 7 }, p);
  assert.ok(centre.vy < 0);
  assert.ok(Math.abs(centre.vx) < 1e-9);
  const right = L.bouncePaddle({ x: p.x + p.w - 4, y: p.y - 3, vx: 0, vy: 200, r: 7 }, p);
  assert.ok(right.vx > 0);
  const falling = { x: 5, y: 100, vx: 0, vy: -200, r: 7 };
  assert.equal(L.bouncePaddle(falling, p), falling);
});

test("brick hit removes exactly one brick and reflects the ball", () => {
  const bricks = L.makeBricks(1);
  const b = bricks[0];
  const ball = { x: b.x + b.w / 2, y: b.y + b.h + 3, vx: 0, vy: -100, r: 7 };
  const res = L.bounceBrick(ball, bricks);
  assert.equal(res.hit, true);
  assert.equal(res.bricks.filter((x) => x.alive).length, bricks.length - 1);
  assert.ok(res.ball.vy > 0, "ball coming up from below must go down");
  assert.equal(L.scoreForBrick(2), 20);
});

test("step scores points when a brick is hit", () => {
  const s = L.createState(1);
  const b = s.bricks[0];
  const playing = {
    ...s,
    status: "playing",
    ball: { x: b.x + b.w / 2, y: b.y + b.h + 9, vx: 0, vy: -60, r: 7 },
  };
  const next = L.step(playing, 1 / 60, {});
  assert.equal(next.score, L.scoreForBrick(1));
  assert.equal(next.best, next.score);
});

test("ball falling past the bottom costs a life; last life means game over", () => {
  const s = { ...L.createState(1), status: "playing", ball: { x: 100, y: L.H + 20, vx: 0, vy: 50, r: 7 } };
  const lost = L.step(s, 1 / 60, {});
  assert.equal(lost.lives, 2);
  assert.equal(lost.status, "ready");
  const last = { ...s, lives: 1 };
  assert.equal(L.step(last, 1 / 60, {}).status, "gameover");
});

test("level clears when all bricks are gone and nextLevel keeps score and lives", () => {
  const s = L.createState(1, 150, 2, 300);
  assert.equal(L.isLevelCleared(s.bricks), false);
  assert.equal(L.isLevelCleared(s.bricks.map((b) => ({ ...b, alive: false }))), true);
  const n = L.nextLevel(s);
  assert.equal(n.level, 2);
  assert.equal(n.score, 150);
  assert.equal(n.lives, 2);
  assert.equal(n.best, 300);
  assert.equal(n.status, "ready");
});

test("launch moves ready ball into play at the level speed", () => {
  const s = L.createState(2);
  const next = L.step(s, 1 / 60, { launch: true });
  assert.equal(next.status, "playing");
  const speed = Math.hypot(next.ball.vx, next.ball.vy);
  assert.ok(Math.abs(speed - L.ballSpeed(2)) < 1e-6);
  assert.ok(next.ball.vy < 0);
});

test("paddle follows pointer and stays inside the field", () => {
  const p = L.makePaddle();
  assert.equal(L.movePaddle(p, 0, 0, -500).x, 0);
  assert.equal(L.movePaddle(p, 0, 0, 9999).x, L.W - p.w);
  const moved = L.movePaddle(p, 1, 0.1, null);
  assert.ok(moved.x > p.x);
});

test("best score only grows", () => {
  assert.equal(L.updateBest(50, 20), 50);
  assert.equal(L.updateBest(50, 80), 80);
});
