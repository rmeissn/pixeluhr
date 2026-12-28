"""Props for videos: signs and displays that fill the whole clock."""

import math
import random

from .gifs import DIGITS, H, W, pack
from .scenes import TAU, Frame, hsv, mix

LETTERS = {
    "A": "010 101 111 101 101", "B": "110 101 110 101 110", "C": "011 100 100 100 011", "D": "110 101 101 101 110",
    "E": "111 100 110 100 111", "G": "011 100 101 101 011", "H": "101 101 111 101 101", "I": "1 1 1 1 1",
    "K": "101 101 110 101 101", "L": "100 100 100 100 111", "M": "10001 11011 10101 10001 10001",
    "N": "1001 1101 1011 1001 1001", "O": "111 101 101 101 111", "P": "110 101 110 100 100", "R": "110 101 110 101 101",
    "S": "011 100 010 001 110", "T": "111 010 010 010 010", "U": "101 101 101 101 111", "V": "101 101 101 101 010",
    "W": "10001 10001 10101 11011 10001", "!": "1 1 1 0 1", "%": "101 001 010 100 101", " ": "0 0 0 0 0",
} | DIGITS  # fmt: skip
BIG = {
    "1": "..##. .###. ..##. ..##. ..##. ..##. .####", "2": ".###. ##.## ...## ..##. .##.. ##... #####",
    "3": "####. ...## ...## .###. ...## ...## ####.", "4": "##.## ##.## ##.## ##### ...## ...## ...##",
    "5": "##### ##... ####. ...## ...## ##.## .###.", "6": ".###. ##... ####. ##.## ##.## ##.## .###.",
    "7": "##### ...## ..##. ..##. .##.. .##.. .##..", "8": ".###. ##.## ##.## .###. ##.## ##.## .###.",
    "9": ".###. ##.## ##.## .#### ...## ...## .###.", "0": ".###. ##.## ##.## ##.## ##.## ##.## .###.",
}  # fmt: skip


def width(text: str) -> int:
    return sum(len(LETTERS[c].split()[0]) + 1 for c in text) - 1


def write(f: Frame, text: str, color, y: float = 1.5, x: float | None = None) -> None:
    x = (W - width(text)) // 2 if x is None else x
    for c in text:
        rows = LETTERS[c].split()
        for dy, row in enumerate(rows):
            for dx, bit in enumerate(row):
                if bit == "1":
                    f.dot(x + dx, y + dy, color)
        x += len(rows[0]) + 1


def fill(f: Frame, color) -> None:
    for y in range(H):
        for x in range(W):
            f.dot(x, y, color)


def border(f: Frame, color) -> None:
    for x in range(W):
        f.dot(x, 0, color), f.dot(x, H - 1, color)
    for y in range(H):
        f.dot(0, y, color), f.dot(W - 1, y, color)


def rec(f, t, n):
    if t % 10 < 6:
        f.art(1, 2, ".rr. rrrr rrrr .rr.")
    write(f, "REC", "w", x=7)
    for x, y in (
        (0, 0),
        (1, 0),
        (0, 1),
        (30, 0),
        (31, 0),
        (31, 1),
        (0, 7),
        (1, 7),
        (0, 6),
        (30, 7),
        (31, 7),
        (31, 6),
    ):
        f.dot(x, y, "s")  # corners like in a viewfinder
    f.art(21, 2, "wwwwwwwww. w.......ww w.......ww wwwwwwwww.")
    for k in range(3):
        for y in (3, 4):
            f.dot(22 + k * 2, y, "g"), f.dot(23 + k * 2, y, "g")


def on_air(f, t, n):
    glow = 0.65 + 0.35 * math.sin(t / n * TAU)
    fill(f, mix((40, 0, 0), (230, 0, 0), glow))
    border(f, (255, 200, 190))
    write(f, "ON AIR", "w")


def live(f, t, n):
    fill(f, "r")
    write(f, "LIVE", "w", x=13)
    r = t % 12 / 4
    for y in range(H):
        for x in range(10):
            d = math.hypot(x - 5, y - 3.5)
            if d < 1.3 or abs(d - 1.3 - r) < 0.5:
                f.dot(x, y, "w")


def denied(f, t, n):
    on = t % 6 < 4
    fill(f, (170, 0, 0) if on else (50, 0, 0))
    write(f, "ACCESS" if t < n // 2 else "DENIED", "w")
    if on:
        border(f, "r")


def granted(f, t, n):
    if t < n // 2:
        for x in range(round(W * (t + 1) / (n // 2))):
            f.dot(x, 7, "g")
        write(f, "ACCESS", "g", y=1)
    else:
        fill(f, (0, 110, 35))
        border(f, "g")
        f.art(2, 2, ".....w w...w. .w.w.. ..w...")
        write(f, "OK!", "w", x=14)


def hacked(f, t, n):
    rnd = random.Random(t // 2)
    for x in range(W):
        head = (t // 2 * (1 + x % 2) + x * 5) % 12
        for y in range(H):
            if 0 <= head - y < 4:
                f.dot(x, y, (0, 110 - (head - y) * 28, 20))
    shift = rnd.choice((-1, 0, 0, 0, 1)) if t % 14 < 5 else 0
    if t % 14 != 2:
        for y in range(1, 7):
            for x in range(4, 28):
                f.dot(x, y, "k")
        write(f, "HACKED", (80, 255, 110), x=4 + shift)


def alarm(f, t, n):
    on = t % 8 < 4
    fill(f, (220, 0, 0) if on else "k")
    write(f, "ALARM", "w" if on else "r")
    for y in range(H):
        for x in (0, 1, 30, 31):
            f.dot(x, y, "y" if (x + y + t) % 4 < 2 else "k")


def warnung(f, t, n):
    for y in range(H):
        for x in range(W):
            f.dot(x, y, "y" if (x + y + t) % 8 < 4 else "k")
    for y in range(H):
        for x in range(10, 22):
            f.dot(x, y, "k")
    if t % 8 < 6:
        f.art(11, 0, "....rr.... ...rrrr... ...rwwr... ..rrwwrr.. ..rrwwrr.. .rrrrrrrr. .rrrwwrrr. rrrrrrrrrr")


def laden(f, t, n):
    p = min(1, t / (n - 14))
    done = p >= 1
    text = f"{int(p * 100)}%"
    write(f, "OK" if done and t % 6 < 4 else "" if done else text, "g" if done else "w", y=0)
    for x in range(1, 31):
        f.dot(x, 6, mix((0, 90, 255), (0, 255, 120), x / 30) if x - 1 < p * 30 else "d")
        f.dot(x, 7, mix((0, 90, 255), (0, 255, 120), x / 30) if x - 1 < p * 30 else "d")


def bombe(f, t, n):
    """Ten seconds of fuse, then three seconds of explosion."""
    fuse, r = 100, t - 100
    if t < fuse:
        left = min(9.9, (fuse - t) / 10)
        hot = left <= 3
        f.art(
            1,
            1,
            "..ddd.. .dsdddd dsddddd ddddddd .ddddd. ..ddd..",
            d=(90, 90, 110) if not (hot and t % 4 < 2) else "r",
        )
        for x in range(8, 8 + math.ceil((fuse - t) / fuse * 6)):
            f.dot(x, 1, "n")
        f.dot(8 + (fuse - t) / fuse * 6, t % 2, "y"), f.dot(9 + (fuse - t) / fuse * 6, 1 - t % 2, "o")
        write(f, f"{int(left)}:{int(left * 10 % 10)}0", "r" if hot and t % 4 < 2 else "w", x=17, y=2)
        return
    rnd = random.Random(t)
    if r < 3:
        return fill(f, "w")
    for y in range(H):
        for x in range(W):
            d = math.hypot((x - 5) * 0.7, y - 4) - r * 1.6
            heat = (1 - r / 30) * (1 if d < 0 else 0) * (0.5 + rnd.random() * 0.5)
            if heat > 0.08:
                f.dot(
                    x,
                    y,
                    mix((60, 10, 0), (255, 140, 0), heat * 2)
                    if heat < 0.5
                    else mix((255, 140, 0), (255, 255, 200), heat * 2 - 1),
                )


def game_over(f, t, n):
    rnd = random.Random(3)
    for _ in range(20):
        f.dot(rnd.randrange(W), (rnd.randrange(H) + t // 3) % H, (45, 0, 60))
    first = t < n // 2
    k = t % (n // 2)
    write(
        f, "GAME" if first else "OVER", "r" if k > 6 else hsv(k / 6), y=max(1.5, 1.5 - 7 + k * 1.4) if k < 6 else 1.5
    )


def winner(f, t, n):
    rnd = random.Random(8)
    for i in range(26):
        x, y = rnd.randrange(W), rnd.randrange(H)
        f.dot(x + (t // 4 + i) % 2, (y + t * (1 + i % 2) * 8 / n * 2) % H, hsv(rnd.random(), 1, 0.7))
    for x in range(2, 30):
        for y in range(1, 7):
            f.dot(x, y, "k")
    write(f, "WINNER", "y" if t % 8 < 5 else "w")


def herzschlag(f, t, n):
    line = [4] * W
    for start in (6, 20):
        for dx, y in enumerate((3, 4, 6, 0, 7, 3, 4)):
            line[start + dx] = y
    head = t % (W + 8)
    for x in range(W):
        age = head - x
        if 0 <= age < 24:
            c = mix((0, 255, 90), (0, 30, 10), age / 24)
            low, high = sorted((line[x], line[max(0, x - 1)]))
            for y in range(low, high + 1):
                f.dot(x, y, "w" if age == 0 else c)


PROPS = {  # id: (draw function, frames, time per frame in 1/100 s)
    "rec": (rec, 20, 10),
    "onair": (on_air, 24, 8),
    "live": (live, 24, 8),
    "denied": (denied, 36, 9),
    "granted": (granted, 36, 8),
    "hacked": (hacked, 48, 7),
    "bombe": (bombe, 130, 10),
    "alarm": (alarm, 16, 8),
    "warnung": (warnung, 16, 9),
    "laden": (laden, 74, 8),
    "herzschlag": (herzschlag, 40, 6),
    "gameover": (game_over, 48, 8),
    "winner": (winner, 48, 8),
}


def countdown(seconds: int) -> bytes:
    """Big digits before the start: first red, then yellow, then green."""
    frames = []
    for s in range(seconds, 0, -1):
        for k in range(5):
            f = Frame()
            color = "g" if s == 1 else "y" if s == 2 else "r"
            digits = str(s)
            x = 16 - len(digits) * 3
            for d in digits:
                f.art(x, 0, BIG[d], **{"#": color})
                x += 6
            for i in range(9 - k * 2):  # lines close in on the number
                for y in (3, 4):
                    f.dot(k * 2 + i - 1, y, color), f.dot(W - k * 2 - i, y, color)
            frames.append((f.im, 20))
    frames += [frames[-1]] * 10  # in case the action comes a moment late
    return pack(frames)
