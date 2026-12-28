"""Draws the preview images of the effects (static/fx). Our own designs, not recordings of the clock.

Run in the project folder: uv run python -m tools.previews
Every loop is seamless: all movements complete whole periods within n frames.
"""

import math
import random
from pathlib import Path

from app.gifs import H, W, pack
from app.scenes import SCENES, TAU, Frame, hsv, mix

OUT = Path(__file__).parent.parent / "static" / "fx"


def paint(f, color):
    for y in range(H):
        for x in range(W):
            f.dot(x, y, color(x, y))


def hue(h, v=1.0, s=0.9):
    return hsv(round(h * 40) / 40, s, round(max(0, min(1, v)) * 12) / 12)


def tri(p):
    return 1 - abs(2 * (p % 1) - 1)


def fade(f, t, n):
    paint(f, lambda x, y: hue(t / n + y / 16 + x / 96))


def moving_line(f, t, n):
    for k in range(4, -1, -1):
        y = 3.5 - 3.5 * math.cos((t - k) / n * TAU * 2)
        for x in range(W):
            f.dot(x, round(y), hue(t / n + x / 64, 1 - k * 0.22))


def brick_breaker(f, t, n):
    def ball(s):
        return 1 + 29 * tri(s / n), 2 + 4 * tri(s * 5 / n)

    for row in range(2):
        for i in range(8):
            gone = False
            for hit in range(n):  # ball at the top: the brick above disappears and returns later
                bx, by = ball(hit)
                if by < 2.4 and int(bx) // 4 == i and (row == 1 or hit > n // 2) and (t - hit) % n < n * 0.45:
                    gone = True
            if not gone:
                for x in range(3):
                    f.dot(i * 4 + x, row, hue(i / 8 + row * 0.08))
    x, y = ball(t)
    for x0 in range(5):
        f.dot(round(min(27, max(0, x - 2))) + x0, 7, "c")
    f.dot(round(x), round(y), "w")


def ping_pong(f, t, n):
    def ball(s):
        return 1 + 29 * tri(s / n), 7 * tri(3 * s / n + 0.15)

    def paddle(hit):
        low = min(5, max(0, round(ball(hit)[1]) - 1))
        return round(low + (5 - 2 * low) * (1 - math.cos((t - hit) / n * TAU)) / 2)

    for y in range(3):
        f.dot(0, paddle(0) + y, "c"), f.dot(W - 1, paddle(n / 2) + y, "p")
    for y in range(0, H, 2):
        f.dot(W // 2, y, "d")
    for k in range(3, -1, -1):
        x, y = ball(t - k)
        f.dot(round(x), round(y), mix((255, 230, 90), (0, 0, 0), k / 4))


def radar(f, t, n):
    beam = t / n
    for y in range(H):
        for x in range(W):
            dx, dy = x - 15.5, (y - 3.5) * 2.4
            age = (beam - math.atan2(dy, dx) / TAU) % 1
            ring = abs(math.hypot(dx, dy) % 7 - 3.5) < 0.6
            f.dot(x, y, mix((0, 45 if ring else 12, 15), (60, 255, 110), round((1 - age * 2.6) * 12) / 12))
    for x, y in ((5, 2), (24, 5), (20, 1), (10, 6)):
        age = (beam - math.atan2((y - 3.5) * 2.4, x - 15.5) / TAU) % 1
        if age < 0.6:
            f.dot(x, y, mix((255, 240, 80), (120, 40, 0), age / 0.6))


def checkerboard(f, t, n):
    swap = (1 - math.cos(t / n * TAU * 2)) / 2
    a, b = hue(t / n), hue(t / n + 0.45, 0.35)
    paint(f, lambda x, y: mix(a, b, round((swap if (x // 4 + y // 4) % 2 else 1 - swap) * 12) / 12))


def cloud(f, t, n):
    p = t / n * TAU

    def color(x, y):
        v = math.sin(x / 7 + p) + math.sin(y / 3 - p + math.sin(x / 9)) + math.sin((x + y * 2) / 11 + math.sin(p))
        return hue(t / n + v * 0.05, 0.85 + v * 0.1, 0.75)

    paint(f, color)


def ripple(f, t, n):
    drops = [(8, 2), (24, 5), (15, 4), (28, 1), (4, 6)]
    light = [[(0, 0, 0)] * W for _ in range(H)]
    for i, (cx, cy) in enumerate(drops):
        age = (t - i * n / len(drops)) % n / (n * 0.45)
        if age >= 1:
            continue
        for y in range(H):
            for x in range(W):
                off = abs(math.hypot(x - cx, (y - cy) * 1.3) - age * 14)
                if off < 1.6:
                    c = hue(0.5 + i * 0.07, (1 - age) * (1 - off / 2))
                    light[y][x] = tuple(max(a, b) for a, b in zip(light[y][x], c, strict=True))
    paint(f, lambda x, y: light[y][x])


SNAKE = (
    [(x, 1) for x in range(3, 14)] + [(14, y) for y in range(1, 6)] + [(x, 6) for x in range(14, 22)]
    + [(22, y) for y in range(6, 2, -1)] + [(x, 2) for x in range(22, 28)] + [(28, y) for y in range(2, 7)]
    + [(x, 7) for x in range(28, 2, -1)] + [(2, y) for y in range(7, 1, -1)] + [(2, 1)]
)  # fmt: skip


def snake(f, t, n):
    apple = next(a for a in (12, 26, 45, 62, n + 12) if a > t)
    f.dot(*SNAKE[apple % n], "r")
    for k in range(9, -1, -1):
        f.dot(*SNAKE[(t - k) % n], mix((190, 255, 60), (0, 90, 50), k / 9))


def sea(f, t, n):
    p = t / n * TAU

    def color(x, y):
        v = math.sin(x / 5 + p + y * 0.5) + math.sin(x / 3.1 - 2 * p + y) * 0.6 + math.sin(y - p) * 0.4
        foam = max(0, v - 1.2)
        return mix(mix((0, 25, 90), (0, 170, 210), round((v + 2) * 4) / 16), (220, 255, 255), round(foam * 5) / 4)

    paint(f, color)


def running_light(f, t, n):
    pos = t / n * 4

    def color(x, y):
        off = min((x - pos) % 4, (pos - x) % 4)
        return hue(x / W, 1 - off * 0.75)

    paint(f, color)


def plasma(f, t, n):
    p = t / n * TAU

    def color(x, y):
        cx, cy = 16 + 11 * math.cos(p), 4 + 4 * math.sin(p)
        v = math.sin(math.hypot(x - cx, y - cy) / 2.6 - p) + math.sin(x / 5 + 2 * p) + math.sin(y / 2.5 - p)
        return hue(0.78 + v * 0.13, 0.7 + v * 0.15)

    paint(f, color)


def code_rain(f, t, n):
    rnd = random.Random(21)
    for x in range(W):
        length, start = rnd.choice((3, 4, 5, 6)), rnd.randrange(n)
        step = rnd.choice((2, 3))
        for head_at in (start, start + n // 2):
            head = ((t - head_at) % n) // step
            for k in range(length + 1):
                if 0 <= head - k < H:
                    f.dot(x, head - k, (210, 255, 220) if k == 0 else (0, 210 - k * 32, 70 - k * 8))


def swirl(direction):
    def draw(f, t, n):
        def color(x, y):
            dx, dy = x - 15.5, (y - 3.5) * 2
            arm = math.atan2(dy, dx) / TAU * 2 + direction * math.hypot(dx, dy) / 13 - t / n
            return hue(arm / 2 + t / n / 2, 0.25 + 0.75 * tri(arm))

        paint(f, color)

    return draw


def eyes(f, t, n):
    look = [(0, 0), (-2, 0), (-2, 1), (0, 1), (2, 0), (2, -1), (0, -1), (0, 0)]
    i = t * len(look) // n
    dx, dy = look[i]
    lid = {0: 3, 1: 1}.get(min(t % (n // 2), -t % (n // 2)), 0)
    for left in (4, 18):
        f.art(
            left,
            0,
            "..wwwwww.. .wwwwwwww. wwwwwwwwww wwwwwwwwww wwwwwwwwww wwwwwwwwww .wwwwwwww. ..wwwwww..",
            w=(225, 235, 255),
        )
        f.art(left + 3 + dx, 2 + dy, ".cc. ckkc ckkc .cc.")
        f.dot(left + 4 + dx, 3 + dy, "w")
        for y in range(lid):
            for x in range(10):
                f.dot(left + x, y, "k"), f.dot(left + x, H - 1 - y, "k")


def stars(f, t, n):
    rnd = random.Random(8)
    for _ in range(34):
        x, y, start = rnd.randrange(W), rnd.randrange(H), rnd.random()
        tint = rnd.choice(((255, 255, 255), (140, 190, 255), (255, 215, 140)))
        glow = max(0, math.sin((t / n + start) * TAU)) ** 2
        if glow > 0.05:
            f.dot(x, y, mix((0, 0, 0), tint, round(glow * 10) / 10))


def waves(f, t, n):
    p = t / n * TAU
    paint(f, lambda x, y: hue(x / W - t / n, 0.6 + 0.4 * math.sin(x / W * TAU * 2 + p + y * 0.35)))


EFFECTS = {  # name on the clock: (draw function, frames, time per frame in 1/100 s)
    "Fade": (fade, 60, 9),
    "MovingLine": (moving_line, 72, 8),
    "BrickBreaker": (brick_breaker, 70, 8),
    "PingPong": (ping_pong, 60, 7),
    "Radar": (radar, 44, 8),
    "Checkerboard": (checkerboard, 64, 9),
    "Fireworks": (SCENES["feuerwerk"][0], 60, 7),
    "PlasmaCloud": (cloud, 78, 9),
    "Ripple": (ripple, 65, 8),
    "Snake": (snake, len(SNAKE), 9),
    "Pacifica": (sea, 74, 8),
    "TheaterChase": (running_light, 8, 8),
    "Plasma": (plasma, 68, 8),
    "Matrix": (code_rain, 62, 7),
    "SwirlIn": (swirl(-1), 42, 8),
    "SwirlOut": (swirl(1), 46, 8),
    "LookingEyes": (eyes, 72, 9),
    "TwinklingStars": (stars, 58, 9),
    "ColorWaves": (waves, 56, 8),
}


def render(name: str) -> bytes:
    draw, n, cs = EFFECTS[name]
    frames = []
    for t in range(n):
        f = Frame()
        draw(f, t, n)
        frames.append((f.im, cs))
    return pack(frames)


if __name__ == "__main__":
    for name in EFFECTS:
        (OUT / f"{name}.gif").write_bytes(render(name))
