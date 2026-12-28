"""All of our own animations for the library."""

from functools import cache

from .gifs import pack
from .props import PROPS
from .scenes import SCENES, Frame

ANIMATIONS = SCENES | PROPS
ONCE = {"bombe": 13}  # plays exactly once, length in seconds


@cache
def render(name: str) -> bytes:
    draw, count, cs = ANIMATIONS[name]
    frames = []
    for t in range(count):
        f = Frame()
        draw(f, t, count)
        frames.append((f.im, cs))
    return pack(frames)
