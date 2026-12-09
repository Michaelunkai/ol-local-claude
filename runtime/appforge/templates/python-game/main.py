"""Entry point.

Play:            python main.py
Headless check:  APPFORGE_SMOKE=1 APPFORGE_SHOT_DIR=<dir> python main.py
                 runs APPFORGE_FRAMES frames with scripted input, saves title.png and
                 gameplay.png into <dir>, prints 'text:' lines and 'frames=.. score=.. state=..'.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from game import config as C  # noqa: E402
from game import render  # noqa: E402
from game import state as S  # noqa: E402
from game import storage  # noqa: E402


def run_play():
    pygame.init()
    screen = pygame.display.set_mode((C.WIDTH, C.HEIGHT))
    pygame.display.set_caption(C.APP_NAME)
    clock = pygame.time.Clock()
    fonts = render.Fonts()
    game = S.Game(seed=pygame.time.get_ticks(), high_score=storage.load_high())
    acc, saved, running = 0.0, False, True
    while running:
        frame_ms = clock.tick(C.FPS)
        acc = min(acc + frame_ms / 1000.0, 0.25)  # clamp so a stall cannot spiral
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    running = False
                elif ev.key == pygame.K_SPACE and game.state != S.PLAYING:
                    game.start()
                    saved = False
        keys = pygame.key.get_pressed()
        left = bool(keys[pygame.K_LEFT] or keys[pygame.K_a])
        right = bool(keys[pygame.K_RIGHT] or keys[pygame.K_d])
        while acc >= C.FIXED_DT:
            game.step(C.FIXED_DT, left=left, right=right)
            acc -= C.FIXED_DT
            if game.state == S.OVER and not saved:
                game.high_score = storage.save_high(game.score)
                saved = True
                break
        render.draw_screen(screen, fonts, game)
        pygame.display.flip()
    pygame.quit()
    return 0


def run_smoke(shot_dir, frames):
    os.environ["SDL_VIDEODRIVER"] = "dummy"  # no window, no popup
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    shot = Path(shot_dir)
    shot.mkdir(parents=True, exist_ok=True)
    pygame.init()
    screen = pygame.display.set_mode((C.WIDTH, C.HEIGHT))
    fonts = render.Fonts()
    game = S.Game(seed=7, high_score=storage.load_high())
    render.draw_screen(screen, fonts, game)
    pygame.image.save(screen, str(shot / "title.png"))
    texts = S.hud_lines(game)
    game.start()
    restarts, shot_at = 0, frames // 2
    for i in range(frames):
        left, right = game.autopilot()
        game.step(C.FIXED_DT, left=left, right=right)
        if game.state == S.OVER:
            restarts += 1
            game.start()
        if i == shot_at:
            render.draw_screen(screen, fonts, game)
            pygame.image.save(screen, str(shot / "gameplay.png"))
            texts += S.hud_lines(game)
    for t in texts:
        print(f"text: {t}")
    print(f"frames={frames} score={game.score} state={game.state} lives={game.lives} "
          f"level={game.level} restarts={restarts}", flush=True)
    pygame.quit()
    return 0


def main():
    if os.environ.get("APPFORGE_SMOKE") == "1":
        shot_dir = os.environ.get("APPFORGE_SHOT_DIR") or str(ROOT / "smoke-shots")
        frames = int(os.environ.get("APPFORGE_FRAMES", "900"))
        return run_smoke(shot_dir, frames)
    return run_play()


if __name__ == "__main__":
    sys.exit(main())
