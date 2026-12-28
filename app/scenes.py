"""Our own animations that fill the whole display (32x8). Each one loops seamlessly."""

import colorsys
import math
import random

from PIL import Image

from .gifs import H, W

TAU = math.tau
INK = {
    "w": (255, 255, 255), "r": (255, 30, 30), "o": (255, 130, 0), "y": (255, 215, 0), "g": (30, 210, 60),
    "b": (40, 90, 255), "c": (0, 210, 255), "p": (255, 90, 190), "v": (160, 60, 255), "n": (130, 75, 30),
    "s": (150, 150, 165), "d": (55, 60, 80), "k": (0, 0, 0), "h": (255, 190, 140),
}  # fmt: skip


class Frame:
    def __init__(self, fill=(0, 0, 0)):
        self.im = Image.new("RGB", (W, H), fill)

    def dot(self, x: float, y: float, color) -> None:
        x, y = math.floor(x), math.floor(y)
        if 0 <= x < W and 0 <= y < H:
            self.im.putpixel((x, y), tuple(max(0, min(255, int(v))) for v in INK.get(color, color)))

    def art(self, x: float, y: float, rows: str, /, **swap) -> None:
        for dy, row in enumerate(rows.split()):
            for dx, ch in enumerate(row):
                if ch != ".":
                    self.dot(x + dx, y + dy, swap.get(ch, ch))


def hsv(h: float, s: float = 1, v: float = 1):
    return tuple(int(c * 255) for c in colorsys.hsv_to_rgb(h % 1, s, v))


def mix(a, b, t: float):
    return tuple(int(p + (q - p) * max(0, min(1, t))) for p, q in zip(a, b, strict=True))


def weltraum(f, t, n):
    rnd = random.Random(4)
    for i in range(26):
        speed = (0.5, 1, 2)[i % 3]
        f.dot((rnd.randrange(W) - t * speed) % W, rnd.randrange(H), ("d", "s", "w")[i % 3])
    f.art((40 - t) % 64 - 8, 1, ".oo. onnn noon .nn.")
    y = 2 + round(math.sin(t / n * TAU * 2))
    f.art(9, y, "ss...... wwwwww.. wwwccwr. wwwwww.. ss......", s="r")
    f.dot(8, y + 1, "o"), f.dot(8, y + 2, "y"), f.dot(8, y + 3, "o")
    if t % 4 < 2:
        f.dot(7, y + 2, "o"), f.dot(6, y + 2, "r")


def aquarium(f, t, n):
    for y in range(H):
        for x in range(W):
            f.dot(x, y, (0, 22 - y * 2, 95 - y * 8))
    for x in (3, 4, 14, 26, 27, 30):
        for k in range(3 + x % 3):
            f.dot(x + round(math.sin(t / n * TAU * 4 + k + x) * 0.6), 7 - k, (0, 130 + 25 * k, 50))
    for i in range(5):
        f.dot((i * 7 + 2) + (t // 5 + i) % 2, 7 - (t / 4 + i * 3) % 11, (120, 190, 255))
    right, left = "o..oo. oooowk oooooo o..oo.", ".yy..y kwyyyy yyyyyy .yy..y"
    f.art(t % 44 - 6, 1 + round(math.sin(t / 7)), right)
    f.art(37 - (t + 18) % 44, 3, left)
    f.art((t * 2) % 88 - 20, 5, "p.pp pppk", k="w")


def feuer(f, t, n):
    a = t / n * TAU
    for x in range(W):
        height = 4.6 + 1.6 * math.sin(x * 0.8 + 3 * a) + 1.3 * math.sin(x * 1.7 - 5 * a) + math.sin(x * 2.9 + 7 * a)
        for y in range(H):
            heat = (height - (H - 1 - y)) / 5
            if heat > 0:
                f.dot(
                    x,
                    y,
                    mix((150, 0, 0), (255, 120, 0), heat * 2.2)
                    if heat < 0.45
                    else mix((255, 120, 0), (255, 240, 120), heat * 2 - 0.9),
                )


def skater(f, t, n):
    for y in range(7):
        for x in range(W):
            f.dot(x, y, mix((35, 10, 70), (190, 60, 90), y / 7))
    f.art(23, 1, ".yy. yyyy yyyy", y=(255, 170, 60))
    for x in range(W):
        wx = (x + t // 2) % 64
        for k in range(round(1.5 + math.sin(wx / 64 * TAU * 3) + 0.6 * math.sin(wx / 64 * TAU * 5))):
            f.dot(x, 6 - k, (45, 15, 65))
        f.dot(x, 7, (95, 95, 115) if (x + t) % 8 else "w")
    jump = 0
    for ox, kind in ((24, "kegel"), (56, "kiste"), (88, "kegel"), (112, "kiste")):
        x = (ox - t) % 128 - 10
        if kind == "kegel":
            f.art(x, 5, ".o. owo")
        else:
            f.art(x, 5, "nnnn nnnn", n=(150, 90, 45))
        if -8 <= x - 7 <= 8:
            jump = max(jump, 3 * (1 - ((x - 7) / 8.5) ** 2))
    y = 2 - round(jump)
    if jump > 1:
        f.art(6, y, ".hh.. cccc. .cc.. .d.d. .....", c="c", d="s"), f.art(6, y + 4, "yyyyy")
    else:
        f.art(6, y, ".hh.. .cc.. .ccc. .d.d. yyyyy", d="s")


def rennauto(f, t, n):
    rnd = random.Random(9)
    for x in range(W):
        for y in range(5):
            f.dot(x, y, (12, 8, 45 + y * 10))
    heights = [rnd.randrange(1, 5) for _ in range(16)]
    for x in range(W):
        wx = (x + t // 2) % 64
        for k in range(heights[wx // 4]):
            f.dot(x, 4 - k, "y" if (wx + k * 3) % 5 == 0 and wx % 4 not in (0, 3) else (45, 45, 85))
        (
            f.dot(x, 5, (70, 70, 80)),
            f.dot(x, 6, "w" if (x + t * 2) % 8 < 4 else (70, 70, 80)),
            f.dot(x, 7, (70, 70, 80)),
        )
    f.art((90 - t * 1.5) % 96 - 12, 3, "..ccc... ccwwccc. bbbbbbby .s...s..", b="c", s="k")
    f.art(8 + round(3 * math.sin(t / n * TAU)), 4, "..rrr... rrccrrr. rrrrrrry .s...s..", s="w" if t % 2 else "s")


def aliens(f, t, n):
    a = ("g..g .gg. gkkg g..g", ".gg. gkkg gggg .gg.")[t // 6 % 2]
    shift = abs((t // 3) % 16 - 8) - 4
    hit = 32 <= t < 58
    for i, c in enumerate("gpcy"):
        if i == 2 and hit:
            if t < 38:
                f.art(18 + shift, 0, "o..o .yy. .yy. o..o")
            continue
        f.art(4 + i * 7 + shift, 0, a, g=c)
    ship = 13 + round(6 * math.sin(t / n * TAU))
    f.art(ship, 6, ".ww. wwww")
    for start, col in ((4, 8), (16, 14), (26, None), (46, 16)):
        k = t - start
        if 0 <= k < 7:
            f.dot((ship if col is None else col) + 1, 5 - k, "r")


def spukhaus(f, t, n):
    for y in range(H):
        for x in range(W):
            f.dot(x, y, mix((8, 6, 35), (50, 20, 80), y / 8))
    rnd = random.Random(2)
    for _ in range(12):
        f.dot(rnd.randrange(12, W), rnd.randrange(5), "s" if (t // 4 + rnd.randrange(8)) % 8 else "d")
    f.art(26, 0, ".hh. hhhh hhhh .hh.", h=(255, 235, 170))
    for x in range(W):
        f.dot(x, 7, (15, 35, 25))
    f.art(0, 0, "...h..... ..hhh.h.. .hhhhhhh. hhhhhhhhh .hhhhhhh. .hhhhhhh. .hhhhhhh. .hhhhhhh.", h=(20, 12, 30))
    for i, (x, y) in enumerate(((3, 2), (2, 4), (6, 4))):
        if (t // 4 + i * 5) % 16:
            f.dot(x, y, "y"), f.dot(x, y + 1, "o")
    f.dot(4, 6, "n"), f.dot(4, 7, "n")
    for start, high in ((0, 1.5), (n // 2, 2.5)):  # ghosts float away from the house
        k = (t - start) % n
        x, y = 7 + k * 0.42, high + math.sin(k / n * TAU * 3)
        glow = mix((60, 40, 90), (225, 240, 255), min(k, 74 - k) / 10)
        if k < 74:
            f.art(x, y, ".www. wkwkw wwwww .wwww ...ww", w=glow)
    k = (t * 0.75) % 48  # bat
    f.art(36 - k, 1 + round(math.sin(t / n * TAU * 4)), ("v...v .vvv.", ".vvv. v...v")[t // 4 % 2], v=(150, 90, 210))


def gewitter(f, t, n):
    flash = t in (10, 11, 14, 41, 42)
    rnd = random.Random(2)
    for y in range(H):
        for x in range(W):
            f.dot(x, y, (150, 160, 210) if flash else (10, 12, 38 + y * 4))
    if t in (10, 11, 14):
        f.art(9, 0, "..y .y. yy. .y. y..", y="w")
    if t in (41, 42):
        f.art(22, 0, ".y. ..y .yy .y. ..y", y="w")
    for x in range(0, W, 4):
        h = rnd.randrange(2, 6)
        for k in range(h):
            for dx in range(4):
                lit = dx in (1, 2) and k % 2 == 1 and rnd.random() < 0.6
                f.dot(x + dx, 7 - k, "y" if lit else (28, 28, 48) if x % 8 else (42, 40, 62))
    for i in range(14):
        f.dot((i * 5 + 1 - t // 2 * 0) % W, (t + i * 3) % 8, (70, 120, 220))


def meer(f, t, n):
    for y in range(H):
        for x in range(W):
            f.dot(x, y, mix((90, 20, 110), (255, 130, 40), y / 4))
    f.art(20, 1, ".yyy. yyyyy yyyyy yyyyy", y=(255, 235, 90))
    f.art(t * 0.5 - 7, 1 + (t // 8) % 2, "...w... ..ww... .www... ...n... nnnnnn. .nnnn..")
    for x in range(W):
        top = 5.2 + 0.7 * math.sin(x / W * TAU * 3 - t / n * TAU * 4)
        for y in range(5, H):
            if y >= round(top):
                glitter = 19 < x < 26 and (x * 3 + y * 5 + t // 3) % 4 == 0
                f.dot(x, y, "y" if glitter else "c" if y == round(top) else (0, 60, 170 - (y - 5) * 25))


def regenbogen(f, t, n):
    for y in range(H):
        for x in range(W):
            f.dot(x, y, hsv(round((x + y * 1.5) / W * 24 + math.sin(y / 2)) / 24 - t / n))


def musik(f, t, n):
    a = t / n * TAU
    for b in range(11):
        v = 4 + 2 * math.sin(a * 3 + b * 1.3) + 1.7 * math.sin(a * 7 - b * 2.1)
        for k in range(H):
            if k < v:
                for dx in (0, 1):
                    f.dot(b * 3 + dx, 7 - k, "g" if k < 4 else "y" if k < 6 else "r")


def disco(f, t, n):
    rnd = random.Random(t // 6)
    for y in range(0, H, 4):
        for x in range(0, W, 4):
            c = hsv(rnd.randrange(8) / 8, 1, 1 if t % 6 < 3 else 0.55)
            for dy in range(4):
                for dx in range(4):
                    f.dot(x + dx, y + dy, c)


def tunnel(f, t, n):
    for y in range(H):
        for x in range(W):
            d = max(abs(x - 15.5) / 2.2, abs(y - 3.5)) + 0.4
            k = math.log(d) * 4 - t / n * 8
            f.dot(x, y, hsv(math.floor(k) / 8, 1, 1 if math.floor(k) % 2 else 0.3))


def lavalampe(f, t, n):
    a = t / n * TAU
    blobs = [(16 + 14 * math.sin(a * p + q), 3.5 + 4 * math.cos(a * r + q), s)
             for p, q, r, s in ((1, 0, 1, 9), (1, 2, 2, 7), (2, 4, 1, 6), (1, 5, 1, 8))]  # fmt: skip
    for y in range(H):
        for x in range(W):
            v = sum(s / ((x - bx) ** 2 * 0.6 + (y - by) ** 2 + 1) for bx, by, s in blobs)
            f.dot(
                x,
                y,
                mix((60, 0, 90), (255, 40, 120), v) if v < 1 else mix((255, 40, 120), (255, 220, 60), (v - 1) / 2),
            )


def feuerwerk(f, t, n):
    rnd = random.Random(5)
    for i in range(12):
        cx, cy, hue = (i * 11 + 4) % W, rnd.randrange(1, 5), rnd.random()
        k = (t - i * n // 12) % n
        if k < 6:
            f.dot(cx, 8 - k * (8 - cy) / 6, "w")
        elif k < 22:
            fade = 1 - (k - 6) / 18
            for ring, sat in ((1, 1), (0.55, 0.3)):
                r = (k - 5) ** 0.7 * ring
                for j in range(14):
                    w = j / 14 * TAU
                    y = cy + 0.5 + math.sin(w) * r * 0.8 + (k - 6) * 0.08
                    f.dot(cx + 0.5 + math.cos(w) * r, y, hsv(hue + 0.05 * (j % 2), sat, fade))


def winter(f, t, n):
    for y in range(H):
        for x in range(W):
            f.dot(x, y, (8, 14, 40 + y * 6))
    f.art(26, 0, ".yy y.. .yy")
    for x in range(W):
        f.dot(x, 7, "w")
        if math.sin(x / 5) > 0.1:
            f.dot(x, 6, (205, 220, 255))
    for x in (1, 7, 27):
        f.art(x, 2, "..g.. .ggg. .ggg. ggggg ..n..", g=(0, 130, 60))
    f.art(15, 2, ".ddd. .www. .kok. wwwww wwwww", d="r", w=(235, 240, 255))
    rnd = random.Random(7)
    for _ in range(18):
        x, y, s = rnd.randrange(W), rnd.randrange(H), rnd.choice((1, 2))
        f.dot((x + math.sin(t / n * TAU * 2 + x)) % W, (y + t * s * 8 / n * 2) % H, "w")


def drache(f, t, n):
    rnd = random.Random(t)
    f.art(0, 0, "...g.g.. ..gggg.. ..gygggg ..gggggg .ggg.... gggggg.. ggggg... gg.gg...")
    k = t % 32
    if k > 5:
        length = min(23, (k - 5) * 3) if k < 26 else 23 - (k - 26) * 4
        for x in range(length):
            spread = 0.6 + x / 7
            for y in range(H):
                off = abs(y - 3 - math.sin(x / 3 - t) * 0.6)
                if off < spread and rnd.random() > x / 45:
                    f.dot(8 + x, y, mix((255, 245, 140), (255, 40, 0), off / spread * 0.6 + x / 40))


SCENES = {  # id: (draw function, frames, time per frame in 1/100 s)
    "weltraum": (weltraum, 64, 7),
    "skater": (skater, 128, 7),
    "drache": (drache, 32, 8),
    "spukhaus": (spukhaus, 128, 8),
    "aliens": (aliens, 96, 7),
    "rennauto": (rennauto, 128, 6),
    "aquarium": (aquarium, 88, 9),
    "feuer": (feuer, 48, 7),
    "gewitter": (gewitter, 64, 7),
    "meer": (meer, 80, 9),
    "feuerwerk": (feuerwerk, 60, 7),
    "musik": (musik, 48, 7),
    "disco": (disco, 48, 7),
    "tunnel": (tunnel, 32, 7),
    "lavalampe": (lavalampe, 64, 8),
    "regenbogen": (regenbogen, 24, 8),
    "winter": (winter, 64, 9),
}
