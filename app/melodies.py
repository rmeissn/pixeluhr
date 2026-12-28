"""Melodies as a grid of notes, converted to RTTTL.

One token is one step (a sixteenth): a note with its octave, "-" holds, "." is free. Every bar has a chord.
The buzzer can only play one tone at a time, so a short bass note fills the free beats (root and fifth in
turn). That way you can hear the harmony. With step=3 the rhythm swings.
"""

import re

SCALE = ["c", "c#", "d", "d#", "e", "f", "f#", "g", "g#", "a", "a#", "b"]
LENGTHS = [
    (32, "1"),
    (24, "2."),
    (16, "2"),
    (12, "4."),
    (8, "4"),
    (6, "8."),
    (4, "8"),
    (3, "16."),
    (2, "16"),
    (1, "32"),
]


def _bass(chord: str, beat: int) -> str:
    root = SCALE.index(re.match(r"[a-g]#?", chord)[0])
    fifth = root + (6 if chord.endswith("0") else 7)
    tone = root if beat % 2 == 0 else fifth
    return f"{SCALE[tone % 12]}{5 if tone < 12 else 6}"


def rtttl(bars: list[tuple[str, str]], bpm: int, step: int, bass: bool = True) -> str:
    slots = []
    for chord, line in bars:
        tokens = line.replace("|", " ").split()
        halves = chord.split("/")
        for i, t in enumerate(tokens):
            if t == "." and bass and i % step == 0:
                part = halves[i * len(halves) // len(tokens)]
                t = _bass(part, i // step)
            slots.append(t)
    notes: list[list] = []
    for t in slots:
        if t == "-" or (t == "." and notes and notes[-1][0] == "p"):
            notes[-1][1] += 2
        else:
            notes.append(["p" if t == "." else t, 2])
    out = []
    for i, (n, length) in enumerate(notes):
        # Equal tones in a row would merge, so leave a short gap
        gap = n != "p" and i + 1 < len(notes) and notes[i + 1][0] == n
        for value, count in [(n, length - gap), ("p", int(gap))]:
            for size, name in LENGTHS:
                while count >= size:
                    pitch = re.match(r"([a-gp]#?)(\d?)", value)
                    dot = "." if name.endswith(".") else ""
                    octave = "" if pitch[2] == "6" else pitch[2]
                    out.append(f"{'' if name == '16' else name.rstrip('.')}{pitch[1]}{dot}{octave}")
                    count -= size
    return f"d=16,o=6,b={bpm}:{','.join(out)}"


SPIELWELT = [
    ("c", "e6 - g6 | .  .  e6 | g6 - a6  | g6 .  e6"),
    ("a", "c#6 - e6 | .  .  c#6 | g6 - f6 | e6 .  c#6"),
    ("d", "d6 - f6 | .  .  d6 | a6 - g#6 | a6 .  f6"),
    ("g", "b5 - d6 | .  .  g6 | f6 - d6  | b5 .  g5"),
    ("c", "e6 - g6 | .  .  e6 | c7 - b6  | c7 .  g6"),
    ("f", "a6 - c7 | .  .  a6 | g#6 - f6 | c7 .  g#6"),
    ("c/g", "g6 - e6 | c6 .  e6 | d6 - d#6 | d6 .  b5"),
    ("c", "c6 .  .  | g6 - f#6 | g6 .  .  | c7 .  ."),
]
RENNEN = [
    ("f", "a6 . c7 a6 | . f6 a6 . | g6 . f6 d6 | . c6 f6 ."),
    ("d", "f#6 . a6 f#6 | . d6 f#6 . | a6 . c7 a6 | . f#6 d6 ."),
    ("g", "g6 . a#6 g6 | . d6 g6 . | a6 . a#6 g6 | . d6 g6 ."),
    ("c", "e6 . g6 e6 | . c6 e6 . | g6 . a#6 g6 | . e6 c6 ."),
    ("f", "a6 . c7 a6 | . f6 a6 . | c7 . a6 f6 | . a6 c7 ."),
    ("f", "d#7 . c7 a6 | . f6 a6 . | d#7 . d7 c7 | . a6 f6 ."),
    ("a#", "d7 . a#6 f6 | . a#6 d7 . | c#7 . a#6 f6 | . a#6 c#7 ."),
    ("f/c", "c7 . a6 . | c7 . a6 . | g6 . e6 . | g6 . c7 ."),
    ("f", "f6 . a6 . | c7 . a6 . | f7 - . . | . . . ."),
]
BURG = [
    ("d", "d6 . . a5 | d6 . f6 . | e6 . d6 . | c#6 . . ."),
    ("a", "c#6 . . a5 | c#6 . e6 . | g6 . e6 . | c#6 . . ."),
    ("d", "d6 . f6 . | a6 . g#6 . | a6 - - . | f6 . d6 ."),
    ("a#", "a#6 - a6 . | a#6 . f6 . | d6 . f6 . | a#6 . . ."),
    ("g", "g6 . a#6 . | a6 . g6 . | d7 - - . | a#6 . g6 ."),
    ("d", "f6 . a6 . | g#6 . a6 . | d7 - - . | a6 . f6 ."),
    ("a", "e6 . g6 . | f6 . e6 . | c#6 . e6 . | g6 . c#6 ."),
    ("d", "d6 . a5 . | f6 . a5 . | d6 - - - | - - . ."),
]
UNTERWASSER = [
    ("c", "e6 - | . g6 | - e6"),
    ("c", "c7 - | . b6 | - a6"),
    ("f", "a6 - | . f6 | - g6"),
    ("f", "g#6 - | . f6 | - d6"),
    ("c", "g6 - | . e6 | - g6"),
    ("a", "c#7 - | . a6 | - g6"),
    ("d", "f6 - | . a6 | - f6"),
    ("g", "b6 - | . g6 | - f6"),
    ("f", "a6 - | . c7 | - a6"),
    ("f", "g#6 - | . c7 | - g#6"),
    ("c", "g6 - | . e6 | - c6"),
    ("a", "e6 - | . g6 | - e6"),
    ("d", "f#6 - | . a6 | - f#6"),
    ("g", "f6 - | . b6 | - g6"),
    ("c", "c7 - | g6 - | e6 -"),
    ("c", "c6 - | - - | . ."),
]
EISWELT = [  # music box in triple time
    ("a", "e7 - | c7 . | b6 ."),
    ("f", "a6 - | c7 . | a6 ."),
    ("c", "g6 - | c7 . | e7 ."),
    ("g", "d7 - | b6 . | g6 ."),
    ("a", "c7 - | a6 . | e6 ."),
    ("f", "f6 - | a6 . | c7 ."),
    ("g", "b6 - | d7 . | b6 ."),
    ("a", "a6 - | - . | . ."),
]
BOSSKAMPF = [
    ("a", "a5 a5 a6 a5 | a5 g6 a5 a5 | e6 a5 a5 f6 | a5 e6 d6 c6"),
    ("a", "a5 a5 a6 a5 | a5 c7 a5 a5 | b6 a5 a5 a6 | a5 g#6 a6 b6"),
    ("f", "f5 f5 a6 f5 | f5 c7 f5 f5 | a6 f5 f5 g6 | f5 a6 c7 a6"),
    ("e", "e5 e5 g#6 e5 | e5 b6 e5 e5 | d7 e5 e5 b6 | e5 g#6 b6 d7"),
    ("a", "a5 a5 c7 a5 | a5 e7 a5 a5 | d7 a5 a5 c7 | a5 b6 c7 a6"),
    ("e", "g#6 . b6 . | d7 . e7 . | a6 . e6 . | a5 - - ."),
]
SIEG = [
    ("c", "c6 e6 g6 | c7 . g6 | c7 - - | . . ."),
    ("g#", "d#7 . c7 | g#6 . c7 | d#7 - - | . . ."),
    ("a#", "d7 . a#6 | f6 . a#6 | d7 - f7 | . . ."),
    ("c", "e7 . c7 | g6 . e7 | c7 - - | - . ."),
]
GAMEOVER = [
    ("c", "c7 . g6 | . . e6 | a6 - g#6 | g6 . ."),
    ("f/g", "f6 . g#6 | f6 . d6 | b5 - d6 | b5 . ."),
    ("c", "c6 - - | - . ."),
]
GEBURTSTAG = [
    ("f", "c6 - . c6"),
    ("f", "d6 - - . | c6 - - . | f6 - - ."),
    ("c", "e6 - - . | . . . . | c6 - . c6"),
    ("c", "d6 - - . | c6 - - . | g6 - - ."),
    ("f", "f6 - - . | . . . . | c6 - . c6"),
    ("f", "c7 - - . | a6 - - . | f6 - - ."),
    ("a#", "e6 - - . | d6 - - . | a#6 - . a#6"),
    ("f/c", "a6 - - . | f6 - - . | g6 - - ."),
    ("f", "f6 - - . | . . . . | f6 - - ."),
]

# Laser (whole-tone scale), hit (diminished) and alarm (tritone) are meant to sound odd.
MELODIES = {  # id: (icon, RTTTL)
    "muenze": ("coins", "d=32,o=6,b=170:g#,b,16e7,p,8e7"),
    "sprung": ("chevrons-up", "d=32,o=5,b=300:g,a#,c#6,e6,g6,a#6,c#7"),
    "powerup": (
        "star",
        "d=32,o=6,b=150:c,e,g,c7,g,c7,16p,f,a,c7,f7,c7,f7,16p,g,b,d7,g7,d7,g7,16p,16c7,16p,8c7",
    ),
    "geheimnis": ("key-round", "d=16,o=6,b=150:g#5,c,d#,g#,p,c7,p,g5,c,e,g,p,c7,p,8e7"),
    "laser": ("zap", "d=32,o=6,b=300:g7,f7,d#7,c#7,b,a,g,f,d#,c#,16p,d#7,c#7,b,a,g,f,d#,c#,b5,a5"),
    "treffer": ("x", "d=32,o=6,b=200:f#,d#,c,a5,16p,d#,c,a5,f#5,16p,8c5"),
    "alarm": ("siren", "d=16,o=6,b=150:a.,32p,d#.7,32p,a.,32p,d#.7,32p,a.,32p,d#.7,32p,a.,32p,d#.7"),
    "sieg": ("trophy", rtttl(SIEG, 125, 3)),
    "gameover": ("skull", rtttl(GAMEOVER, 95, 3)),
    "spielwelt": ("gamepad-2", rtttl(SPIELWELT, 112, 3)),
    "bosskampf": ("swords", rtttl(BOSSKAMPF, 140, 4)),
    "burg": ("castle", rtttl(BURG, 105, 4)),
    "eiswelt": ("snowflake", rtttl(EISWELT, 85, 2)),
    "unterwasser": ("waves", rtttl(UNTERWASSER, 88, 2)),
    "rennen": ("car", rtttl(RENNEN, 125, 4)),
    "geburtstag": ("cake", rtttl(GEBURTSTAG, 140, 4)),
}
