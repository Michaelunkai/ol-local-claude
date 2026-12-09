"""pygame drawing only. Reads Game state, never changes it."""
import pygame

from game import config as C
from game import state as S

BG = (18, 22, 40)
GRID = (28, 34, 60)
PLAYER = (80, 200, 255)
COIN = (255, 210, 60)
ROCK = (150, 150, 160)
TEXT = (240, 240, 245)


class Fonts:
    def __init__(self):
        self.big = pygame.font.Font(None, 48)
        self.small = pygame.font.Font(None, 30)


def _text(surf, font, text, pos, center=False):
    img = font.render(text, True, TEXT)
    rect = img.get_rect(center=pos) if center else img.get_rect(topleft=pos)
    surf.blit(img, rect)


def _background(surf):
    surf.fill(BG)
    for x in range(0, C.WIDTH, 40):
        pygame.draw.line(surf, GRID, (x, 0), (x, C.HEIGHT))
    for y in range(0, C.HEIGHT, 40):
        pygame.draw.line(surf, GRID, (0, y), (C.WIDTH, y))


def draw_screen(surf, fonts, game):
    _background(surf)
    if game.state == S.PLAYING:
        for it in game.items:
            rect = pygame.Rect(int(it["x"]), int(it["y"]), it["w"], it["h"])
            if it["kind"] == "coin":
                pygame.draw.circle(surf, COIN, rect.center, it["w"] // 2)
            else:
                pygame.draw.rect(surf, ROCK, rect, border_radius=4)
        pygame.draw.rect(surf, PLAYER,
                         pygame.Rect(int(game.player_x), C.PLAYER_Y, C.PLAYER_W, C.PLAYER_H),
                         border_radius=6)
        y = 8
        for line in S.hud_lines(game):
            _text(surf, fonts.small, line, (10, y))
            y += 26
        return
    y = C.HEIGHT // 3
    for i, line in enumerate(S.hud_lines(game)):
        _text(surf, fonts.big if i == 0 else fonts.small, line, (C.WIDTH // 2, y), center=True)
        y += 60 if i == 0 else 30
    for i in range(12):
        pygame.draw.circle(surf, COIN, (40 + i * 36, C.HEIGHT - 60), 10)
