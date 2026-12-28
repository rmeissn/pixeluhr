"""GIFs for the clock: full 32x8 frames without transparency, as the firmware's player needs them."""

import struct
from io import BytesIO

from PIL import Image, ImageSequence

W, H = 32, 8
DIGITS = {
    "0": "111 101 101 101 111",
    "1": "010 110 010 010 111",
    "2": "111 001 111 100 111",
    "3": "111 001 111 001 111",
    "4": "101 101 111 001 001",
    "5": "111 100 111 001 111",
    "6": "111 100 111 101 111",
    "7": "111 001 001 001 001",
    "8": "111 101 111 101 111",
    "9": "111 101 111 001 111",
    ":": "0 1 0 1 0",
    "M": "10001 11011 10101 10001 10001",
    "I": "1 1 1 1 1",
    "N": "1001 1101 1011 1001 1001",
    " ": "0 0 0 0 0",
}
# Hourglass: # frame, digits = order in which the sand drains at the top and fills up at the bottom
GLASS = ["#####", "#132#", "#465#", ".#7#.", "..#..", ".#d#.", "#bac#", "#####"]
BLACK, WHITE, RED, GREEN, GREY = range(5)
TIMER_PALETTE = [(0, 0, 0), (255, 255, 255), (255, 0, 0), (0, 255, 0), (150, 150, 150)]


def _lzw(pixels: bytes, min_size: int) -> bytes:
    clear, end = 1 << min_size, (1 << min_size) + 1
    table = {bytes([i]): i for i in range(clear)}
    size, nxt = min_size + 1, end + 1
    acc = bits = 0
    out = bytearray()

    def put(code: int) -> None:
        nonlocal acc, bits
        acc |= code << bits
        bits += size
        while bits >= 8:
            out.append(acc & 255)
            acc >>= 8
            bits -= 8

    put(clear)
    cur = b""
    for p in pixels:
        new = cur + bytes([p])
        if new in table:
            cur = new
            continue
        put(table[cur])
        table[new] = nxt
        if nxt == 1 << size:
            size += 1
        nxt += 1
        cur = bytes([p])
    put(table[cur])
    put(end)
    if bits:
        out.append(acc & 255)
    return bytes(out)


def encode(frames: list[tuple[bytes, int]], palette: list[tuple[int, int, int]]) -> bytes:
    """frames: (256 palette indices, time in 1/100 s)."""
    depth = max(2, (len(palette) - 1).bit_length())
    colors = palette + [(0, 0, 0)] * ((1 << depth) - len(palette))
    out = bytearray(b"GIF89a" + struct.pack("<HHBBB", W, H, 0x80 | 0x70 | (depth - 1), 0, 0))
    for c in colors:
        out += bytes(c)
    out += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
    for px, cs in frames:
        out += b"\x21\xf9\x04\x04" + struct.pack("<H", cs) + b"\x00\x00"
        out += b"\x2c" + struct.pack("<HHHHB", 0, 0, W, H, 0) + bytes([depth])
        data = _lzw(px, depth)
        for i in range(0, len(data), 255):
            block = data[i : i + 255]
            out += bytes([len(block)]) + block
        out += b"\x00"
    return bytes(out + b"\x3b")


def timer_frame(rest: int, total: int, minutes_only: bool = False) -> bytes:
    """Hourglass, time left as H:MM:SS and a bar (green = time left).

    With minutes_only it just says "12 MIN" until the last minute, and the sand does not visibly fall."""
    calm = minutes_only and rest > 60
    px = bytearray(W * H)
    gone = 1 - rest / total
    top_empty, bottom_full = int(gone * 7), round(gone * 3)
    for y, row in enumerate(GLASS):
        for x, ch in enumerate(row, 1):
            if ch == "#":
                ink = GREY
            elif ch.isdigit():
                ink = RED if int(ch) > top_empty else BLACK
            elif ch in "abc":
                ink = RED if "abc".index(ch) < bottom_full else BLACK
            elif ch == "d":  # falling grain of sand
                ink = RED if calm or (rest % 2 and rest) else BLACK
            else:
                ink = BLACK
            px[y * W + x] = ink
    text = f"{rest // 3600}:{rest // 60 % 60:02d}:{rest % 60:02d}"
    x = 9
    if calm:
        text = f"{-(-rest // 60)} MIN"
        x = 9 if len(text) == 6 else 11
    for ch in text:
        rows = DIGITS[ch].split()
        for y, row in enumerate(rows, 1):
            for dx, bit in enumerate(row):
                if bit == "1":
                    px[y * W + x + dx] = RED if rest <= 10 else WHITE
        x += len(rows[0]) + 1
    left = -(-24 * rest // total)
    for i in range(24):
        px[7 * W + 8 + i] = GREEN if i < left else WHITE
    return bytes(px)


def countdown(start: int, count: int, total: int, minutes_only: bool = False) -> bytes:
    """Countdown from `start` seconds with `count` one-second frames."""
    # The clock takes about 0.5 % longer per frame (measured), so every other frame is 10 ms shorter.
    frames = [(timer_frame(r, total, minutes_only), 99 if r % 2 else 100) for r in range(start, start - count, -1)]
    # Hold the last frame for about 5 s (or the GIF starts over). Many short frames instead of one long one,
    # because the clock waits for the old frame to finish before it switches to the next GIF.
    frames += [(timer_frame(start - count, total, minutes_only), 10)] * 50
    return encode(frames, TIMER_PALETTE)


def pack(frames: list[tuple[Image.Image, int]]) -> bytes:
    """32x8 images with a shared palette (64 colours) as a GIF."""
    strip = Image.new("RGB", (W, H * len(frames)))
    for i, (f, _) in enumerate(frames):
        strip.paste(f, (0, i * H))
    q = strip.quantize(64, dither=Image.Dither.NONE)
    flat = q.getpalette()[: 64 * 3]
    pal = [tuple(flat[i : i + 3]) for i in range(0, len(flat), 3)]
    raw = q.tobytes()
    return encode([(raw[i * W * H : (i + 1) * W * H], cs) for i, (_, cs) in enumerate(frames)], pal)


def convert(data: bytes, layout: str = "einzeln", max_frames: int = 60) -> bytes:
    """Fit any GIF/PNG to 32x8. Small images stand alone in the middle ("einzeln"), fill the display
    side by side ("viermal") or run across it once ("lauf")."""
    sprites = []
    with Image.open(BytesIO(data)) as im:
        for i, fr in enumerate(ImageSequence.Iterator(im)):
            if i >= max_frames:
                break
            ms = fr.info.get("duration", 100) or 100
            rgba = fr.convert("RGBA")
            if rgba.width > W or rgba.height > H:
                rgba.thumbnail((W, H), Image.Resampling.LANCZOS)
            sprites.append((rgba, max(4, ms // 10)))
    w, h = sprites[0][0].size

    def place(sprite: Image.Image, xs) -> Image.Image:
        canvas = Image.new("RGBA", (W + 2 * w, H), (0, 0, 0, 255))
        for x in xs:
            canvas.alpha_composite(sprite, (x + w, (H - h) // 2))
        return canvas.crop((w, 0, w + W, H)).convert("RGB")

    if layout == "lauf" and w <= W // 2:
        ends, total = [], 0
        for _, cs in sprites:
            ends.append(total := total + cs)
        frames = []
        for k in range(W + w):
            now = k * 8 % total
            frames.append((place(next(s for (s, _), e in zip(sprites, ends, strict=True) if now < e), [k - w]), 8))
        return pack(frames)
    copies = W // w if layout == "viermal" else 1
    left = (W - copies * w) // 2
    return pack([(place(s, [left + i * w for i in range(copies)]), cs) for s, cs in sprites])
