"""Game constants. Tune the game here, not in the loop."""

APP_NAME = "__APP_NAME__"
APP_SLUG = "__APP_SLUG__"

WIDTH = 480
HEIGHT = 640
FPS = 60
FIXED_DT = 1.0 / 60.0          # logic step in seconds (fixed timestep)

START_LIVES = 3
PLAYER_W = 70
PLAYER_H = 16
PLAYER_Y = HEIGHT - 40
PLAYER_SPEED = 420.0           # pixels per second
ITEM_SIZE = 26
COIN_POINTS = 10
LEVEL_EVERY = 10               # points per level
BASE_FALL_SPEED = 140.0        # pixels per second at level 1
