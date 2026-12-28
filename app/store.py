"""Settings and pictures as a JSON file, plus password and quiet hours."""

import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, time, timedelta
from pathlib import Path

DEFAULTS = {
    "max_volume": 15,
    "volume": 10,
    "rules": {
        "enabled": False,
        "quiet_brightness": 10,
        "woche": {"leise": "20:00", "aus": "21:00", "an": "06:30"},
        "ende": {"leise": "21:00", "aus": "22:00", "an": "08:00"},
    },
    "password": None,
    "drawings": [],
    "kept": [],
    "melodies": [],
    # Survives a server restart: mode, brightness before quiet hours, what is running
    "mode": "an",
    "before": None,
    "active": {},
    "timer": None,
    # Remembered clock and its login. The password is stored in plain text because the app has to log in with it.
    "clock": {"id": "", "url": ""},
    "clock_auth": None,
}


class Store:
    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self.file = folder / "daten.json"
        self.data = json.loads(json.dumps(DEFAULTS))
        if self.file.exists():
            self.data |= json.loads(self.file.read_text())

    def save(self) -> None:
        tmp = self.file.with_suffix(".tmp")
        tmp.touch(mode=0o600)
        tmp.write_text(json.dumps(self.data, ensure_ascii=False))
        os.replace(tmp, self.file)

    def set_password(self, pw: str) -> None:
        salt = secrets.token_bytes(16)
        self.data["password"] = f"{salt.hex()}:{_hash(pw, salt)}"
        self.save()

    def check_password(self, pw: str) -> bool:
        if not (stored := self.data["password"]):
            return False
        salt, digest = stored.split(":")
        return hmac.compare_digest(digest, _hash(pw, bytes.fromhex(salt)))


def _hash(pw: str, salt: bytes) -> str:
    return hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def mode_at(now: datetime, rules: dict) -> str:
    """'an' (on), 'leise' (quiet) or 'aus' (off). An evening belongs to the day it starts on (Fri and Sat = weekend)."""
    if not rules["enabled"]:
        return "an"
    for back in (1, 0):
        day = now.date() - timedelta(days=back)
        r = rules["ende" if day.weekday() in (4, 5) else "woche"]

        def at(key: str, d=day, r=r) -> datetime:
            return datetime.combine(d, time.fromisoformat(r[key]), now.tzinfo)

        def evening(key: str, r=r, day=day, at=at) -> datetime:
            """Times earlier than the morning are already past midnight."""
            return at(key, day + timedelta(days=1) if r[key] < r["an"] else day)

        quiet, off, on = evening("leise"), evening("aus"), at("an", day + timedelta(days=1))
        if off <= now < on:
            return "aus"
        if quiet <= now < min(off, on):
            return "leise"
    return "an"
