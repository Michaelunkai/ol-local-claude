"""Pure game logic: no pygame, no files, no clock. Unit-tested in tests/ without a window.

Coins (+points) fall from the top. Rocks (-1 life) fall too. Move the player with
LEFT/RIGHT or A/D. Lives run out -> game over. Every LEVEL_EVERY points = one level faster.
"""
import random

from game import config as C

TITLE, PLAYING, OVER = "title", "playing", "over"


def rects_overlap(a, b):
    """Axis-aligned overlap of two (x, y, w, h) rects. Rects that only touch do not overlap."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def clamp(value, lo, hi):
    return max(lo, min(hi, value))


def level_for_score(score):
    return 1 + max(0, score) // C.LEVEL_EVERY


def fall_speed(level):
    return C.BASE_FALL_SPEED * (1.0 + 0.15 * (level - 1))


def spawn_interval(level):
    return max(0.35, 1.0 - 0.06 * (level - 1))


class Game:
    def __init__(self, width=C.WIDTH, height=C.HEIGHT, seed=1, high_score=0):
        self.width = width
        self.height = height
        self.rng = random.Random(seed)
        self.high_score = high_score
        self.state = TITLE
        self.reset()

    def reset(self):
        self.score = 0
        self.lives = C.START_LIVES
        self.level = 1
        self.player_x = (self.width - C.PLAYER_W) / 2
        self.items = []
        self.spawn_timer = 0.0

    def start(self):
        if self.state != PLAYING:
            self.reset()
            self.state = PLAYING

    @property
    def player_rect(self):
        return (self.player_x, C.PLAYER_Y, C.PLAYER_W, C.PLAYER_H)

    def spawn(self):
        kind = "coin" if self.rng.random() < 0.7 else "rock"
        x = self.rng.uniform(0, self.width - C.ITEM_SIZE)
        self.items.append({"kind": kind, "x": x, "y": -float(C.ITEM_SIZE),
                           "w": C.ITEM_SIZE, "h": C.ITEM_SIZE})

    def step(self, dt, left=False, right=False):
        """Advance one fixed logic step of dt seconds. Does nothing outside PLAYING."""
        if self.state != PLAYING:
            return
        direction = (1 if right else 0) - (1 if left else 0)
        self.player_x = clamp(self.player_x + direction * C.PLAYER_SPEED * dt,
                              0, self.width - C.PLAYER_W)
        self.spawn_timer += dt
        if self.spawn_timer >= spawn_interval(self.level):
            self.spawn_timer = 0.0
            self.spawn()
        speed = fall_speed(self.level)
        kept = []
        for it in self.items:
            it["y"] += speed * dt
            if rects_overlap((it["x"], it["y"], it["w"], it["h"]), self.player_rect):
                self._collect(it)
            elif it["y"] < self.height:
                kept.append(it)
        self.items = kept
        self.level = level_for_score(self.score)
        if self.lives <= 0:
            self._game_over()

    def _collect(self, it):
        if it["kind"] == "coin":
            self.score += C.COIN_POINTS
        else:
            self.lives -= 1

    def _game_over(self):
        self.state = OVER
        self.high_score = max(self.high_score, self.score)

    def autopilot(self):
        """Scripted input for smoke runs: returns (left, right). Dodges rocks, chases coins."""
        px = self.player_x + C.PLAYER_W / 2
        for it in sorted(self.items, key=lambda i: -i["y"]):
            if it["kind"] == "rock" and it["y"] > self.height * 0.45:
                cx = it["x"] + it["w"] / 2
                if abs(cx - px) < C.PLAYER_W / 2 + it["w"] / 2 + 6:
                    return (cx > px, cx <= px)  # step away from the rock
        coins = [i for i in self.items if i["kind"] == "coin"]
        cx = self.width / 2
        if coins:
            target = max(coins, key=lambda i: i["y"])
            cx = target["x"] + target["w"] / 2
        return (cx < px - 4, cx > px + 4)


def hud_lines(game):
    """Every visible text the game shows, in order. Smoke mode prints these as 'text:' lines."""
    if game.state == TITLE:
        return [f"{C.APP_NAME} - press SPACE", f"BEST {game.high_score}"]
    if game.state == OVER:
        return ["GAME OVER", f"SCORE {game.score}", f"BEST {game.high_score}",
                "press SPACE to play again"]
    return [f"SCORE {game.score}", f"LIVES {game.lives}", f"LEVEL {game.level}"]
