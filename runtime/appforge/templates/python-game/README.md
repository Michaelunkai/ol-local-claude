# __APP_NAME__

A small 2D catch game in pygame. Catch coins, dodge rocks, survive as long as you can.

## Run

    python main.py

Keys: LEFT/RIGHT or A/D to move, SPACE to start, ESC to quit. Best score is saved in
`%APPDATA%\__APP_SLUG__\highscore.json`.

## Test

    python -m unittest discover -s tests -v

Tests cover pure logic (collision, scoring, levels, game over, storage) and need no window.

## Headless smoke run

    APPFORGE_SMOKE=1 APPFORGE_SHOT_DIR=out python main.py

Runs 900 frames with scripted input, writes `title.png` and `gameplay.png`, and prints
`text:` lines plus `frames=.. score=.. state=..`.

## How to extend

- New constants (speed, sizes, points): `game/config.py`.
- New rules (new item kind, lives, power-ups): `game/state.py`. Add a unit test in `tests/` first.
- New drawing: `game/render.py`. Only read state there, never change it.
- Keep `APPFORGE_SMOKE` working. Any change must still print `score=` and save both screenshots.
