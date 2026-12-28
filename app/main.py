import asyncio
import contextlib
import json
import logging
import os
import re
import secrets
import time
import unicodedata
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import httpx
from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import gifs
from .animations import ANIMATIONS, ONCE, render
from .clock import Clock, ClockError, ClockLocked
from .melodies import MELODIES
from .props import PROPS
from .props import countdown as start_countdown
from .scenes import SCENES
from .store import Store, mode_at

ROOT = Path(__file__).parent.parent
TZ = ZoneInfo(os.environ.get("TZ", "Europe/Berlin"))
LAMETRIC = "https://developer.lametric.com"
log = logging.getLogger("pixeluhr")

Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Clock24 = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Pixels = Annotated[list[Annotated[int, Field(ge=0, le=0xFFFFFF)]], Field(min_length=256, max_length=256)]

SCREENS = {"TIM": "Time", "DAT": "Date", "TEMP": "Temperature", "HUM": "Humidity", "BAT": "Battery"}

# How long to show something, in seconds; None = until stopped
Seconds = Annotated[int | None, Field(ge=1, le=3600)]
# Delayed start with a countdown on the clock
Delay = Literal[0, 3, 5, 10]


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=120)
    color: Color = "#FFFFFF"
    rainbow: bool = False
    melody: str | None = None
    style: Literal["normal", "blinken", "pulsieren", "verlauf"] = "normal"
    color2: Color = "#00C8FF"  # second colour of the gradient
    speed: Literal["langsam", "normal", "schnell"] = "normal"
    effect: Annotated[str, Field(pattern=r"^[A-Za-z]{1,20}$")] | None = None  # background
    seconds: Seconds = 15
    delay: Delay = 0


class Show(BaseModel):
    pixels: Pixels
    keep: bool = False
    seconds: Seconds = 15
    delay: Delay = 0


class Clip(BaseModel):
    id: Annotated[int, Field(ge=1, le=10_000_000)] | Literal[tuple(ANIMATIONS)]
    layout: Literal["einzeln", "viermal", "lauf"] = "viermal"
    keep: bool = False
    seconds: Seconds = 15
    delay: Delay = 0


class Effect(BaseModel):
    name: str = Field(pattern=r"^[A-Za-z]{1,20}$")
    seconds: Seconds = 15
    delay: Delay = 0


class Overlay(BaseModel):
    name: Literal["clear", "snow", "rain", "drizzle", "storm", "thunder", "frost"]
    seconds: Seconds = None
    delay: Delay = 0


class Mood(BaseModel):
    color: Color | None = None
    brightness: int = Field(80, ge=5, le=120)
    seconds: Seconds = None
    delay: Delay = 0


class ClockSettings(BaseModel):
    design: int | None = Field(None, ge=0, le=6)
    color: Color | None = None
    brightness: int | None = Field(None, ge=1, le=255)
    auto_brightness: bool | None = None
    volume: int | None = Field(None, ge=0, le=30)


class Screens(BaseModel):
    TIM: bool
    DAT: bool
    TEMP: bool
    HUM: bool
    BAT: bool


class TimerIn(BaseModel):
    seconds: int = Field(ge=5, le=5940)
    minutes_only: bool = False  # show seconds only in the last minute
    melody: str | None = "sieg"  # sound at the end, null = none
    lang: Literal["en", "de"] | None = None  # language of the final message, default: Accept-Language


class Password(BaseModel):
    password: str = Field(min_length=4, max_length=100)


class Times(BaseModel):
    leise: Clock24
    aus: Clock24
    an: Clock24


class ClockAccess(BaseModel):
    id: str | None = Field(None, max_length=60)
    user: str = Field("", max_length=60)
    password: str | None = Field(None, max_length=100)  # None = unchanged


class OwnMelody(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    notes: str = Field(max_length=1500)


class Rules(BaseModel):
    enabled: bool
    quiet_brightness: int = Field(ge=1, le=255)
    woche: Times
    ende: Times


class Admin(BaseModel):
    max_volume: int = Field(ge=0, le=30)
    rules: Rules


class Timer:
    """Uploads the countdown to the clock as GIFs, piece by piece. The clock does the counting, so Wi-Fi lag does not matter."""

    FIRST, CHUNK, LEAD, RETRY = 120, 240, 25, 3

    def __init__(self, clock: Clock, finished: Callable):
        self.clock, self.finished = clock, finished
        self.end: float | None = None
        self.total = 0
        self.minutes_only = False
        self.task: asyncio.Task | None = None

    @property
    def rest(self) -> float:
        return max(0.0, self.end - time.monotonic()) if self.end else 0.0

    @property
    def running(self) -> bool:
        return bool(self.task and not self.task.done())

    async def _load(self, name: str, start: int, count: int) -> None:
        data = await asyncio.to_thread(gifs.countdown, start, count, self.total, self.minutes_only)
        await self.clock.upload_icon(name, data)

    async def _play(self, name: str, seconds: int) -> None:
        await self.clock.post(
            "/api/notify", json={"icon": name, "stack": False, "duration": seconds + 5, "wakeup": False}
        )

    async def start(self, seconds: int, minutes_only: bool = False, total: int | None = None) -> None:
        await self.cancel()
        self.minutes_only = minutes_only
        self.total = total or seconds
        count = min(self.FIRST, seconds)
        await self._load("timer0", seconds, count)
        sent = time.monotonic()
        await self._play("timer0", count)
        self.end = (sent + time.monotonic()) / 2 + seconds  # the clock counts from when it received this
        self.task = asyncio.create_task(self._run(seconds - count))

    async def _run(self, left: int) -> None:
        n = 0
        try:
            while left > 0:
                count = min(self.CHUNK, left)
                name = f"timer{1 + n % 2}"  # timer0 stays on the clock for a quick start
                await self._until(left + self.LEAD)
                try:
                    await self._load(name, left, count)
                    await self._until(left)
                    await self._play(name, count)
                except ClockError as e:
                    # Try again shortly, from the time that is left by then if necessary
                    log.warning("Could not send this part of the timer: %s", e)
                    await asyncio.sleep(self.RETRY)
                    left = max(0, min(left, int(self.rest) - self.RETRY))
                    continue
                n += 1
                left -= count
            await self._until(0)
            await self.finished()
        finally:
            self.end = None

    async def _until(self, rest: float) -> None:
        await asyncio.sleep(max(0, self.end - rest - time.monotonic()))

    async def cancel(self) -> None:
        if self.running:
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task
            await self.clock.post("/api/notify/dismiss")
        self.end = None


async def persistent(action: Callable, tries: int = 5) -> None:
    """Retry a few times when the Wi-Fi drops out."""
    for i in range(tries):
        try:
            return await action()
        except ClockError as e:
            log.warning("Attempt %d of %d: %s", i + 1, tries, e)
            if i + 1 < tries:
                await asyncio.sleep(Timer.RETRY)


# Typographic characters from the iPhone that the clock lacks
PLAIN = str.maketrans(
    {"’": "'", "‘": "'", "‚": "'", "“": '"', "”": '"', "„": '"', "–": "-", "—": "-", "…": "...", "\u00a0": " "}
)


def readable(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(PLAIN)
    return " ".join("".join(c if " " <= c <= "~" or "¡" <= c <= "ÿ" or c == "€" else " " for c in text).split())


TEXTS = {p.stem: json.loads(p.read_text()) for p in (ROOT / "static" / "i18n").glob("*.json")}


def clock_text(key: str, lang: str) -> str:
    """Texts shown on the clock. Everything else is translated in the browser."""
    return TEXTS.get(lang, TEXTS["en"])[key]


KEPT_SPACE = 32 * 1024  # Space on the clock for kept clips, the rest is for timers and current clips


def create_app(clock: Clock | None = None, data: Path | None = None, watch: bool = True) -> FastAPI:
    store = Store(data or Path(os.environ.get("DATA_DIR", ROOT / "data")))

    try:
        store.save()
    except OSError as e:
        log.error("The data folder %s is not writable for user %d: %s", store.file.parent, os.getuid(), e)

    def bound(clock_id: str, url: str) -> None:
        store.data["clock"] = {"id": clock_id, "url": url}
        store.save()

    clock = clock or Clock(
        os.environ.get("CLOCK_URL", ""),
        auth=store.data["clock_auth"] or (os.environ.get("CLOCK_USER", ""), os.environ.get("CLOCK_PASSWORD", "")),
        known=(store.data["clock"]["id"], store.data["clock"]["url"]),
        on_bound=bound,
    )
    if (pw := os.environ.get("ELTERN_PASSWORT")) and not store.data["password"]:
        store.set_password(pw)
    web = httpx.AsyncClient(timeout=12, follow_redirects=True)
    sessions: set[str] = set()
    cache: dict = {}
    state = {
        "first": True,
        "uptime": 0,
        "slot": 0,
        "fails": 0,
        "locked": 0.0,
        "ton": None,
        "lang": "en",
        "start": None,
    }
    stage = asyncio.Lock()  # one change at a time, otherwise two quick taps overtake each other

    def mode() -> str:
        return mode_at(datetime.now(TZ), store.data["rules"])

    # What is running: the clock ends "bild" itself, the server has to reset "licht" and "wetter".
    active: dict[str, dict] = {}

    def started(
        slot: str, label: str, seconds: int | None, cleanup: Callable | None = None, since: float | None = None
    ) -> None:
        ended(slot, save=False)
        until = (since or time.monotonic()) + seconds if seconds else None
        item = {"label": label, "until": until, "total": seconds, "task": None}
        if cleanup and seconds:

            async def later() -> None:
                await asyncio.sleep(seconds)
                active.pop(slot, None)
                await persistent(cleanup)
                remember()

            item["task"] = asyncio.create_task(later())
        active[slot] = item
        remember()

    def ended(slot: str, save: bool = True) -> None:
        if item := active.pop(slot, None):
            if item["task"]:
                item["task"].cancel()
            if save:
                remember()

    def remember() -> None:
        now, wall = time.monotonic(), time.time()
        store.data["active"] = {
            slot: {"label": i["label"], "total": i["total"], "until": i["until"] and wall + i["until"] - now}
            for slot, i in active.items()
        }
        store.save()

    async def resume() -> None:
        """After a server restart, carry on from where the clock is."""
        now = time.time()
        for slot, i in list(store.data["active"].items()):
            left = i["until"] and i["until"] - now
            cleanup = {"licht": light_off, "wetter": weather_off}.get(slot)
            if left is None or left > 0:
                started(slot, i["label"], left, cleanup)
                active[slot]["total"] = i["total"]
            elif cleanup:
                await persistent(cleanup)
        if t := store.data["timer"]:
            left = int(t["end"] - now) - 1
            if left >= 5:
                async with stage:
                    state["ton"], state["lang"] = t["melody"], t.get("lang") or "en"
                    # Do not overwrite the file while the clock is still playing it
                    await persistent(lambda: clock.post("/api/notify/dismiss"))
                    await persistent(lambda: timer.start(left, t["minutes_only"], t["total"]))
            else:
                store.data["timer"] = None
        remember()

    def running() -> list[dict]:
        if timer.running:
            return [{"label": "timer", "rest": round(timer.rest, 2), "total": timer.total}]
        now = time.monotonic()
        for slot in [s for s, i in active.items() if i["until"] and i["until"] <= now]:
            if not active[slot]["task"]:
                active.pop(slot)
        return [
            {
                "label": i["label"],
                "rest": round(max(0, i["until"] - now), 2) if i["until"] else None,
                "total": i["total"],
            }
            for i in active.values()
        ]

    async def notify(label: str, body: dict, seconds: int | None) -> None:
        length = {"duration": seconds} if seconds else {"hold": True}
        await clear_light()
        sent = time.monotonic()
        await clock.post("/api/notify", json=body | length | {"stack": False})
        started("bild", label, seconds, since=(sent + time.monotonic()) / 2)

    def forget_start() -> None:
        if state["start"]:
            state["start"].cancel()
            state["start"] = None

    async def launch(delay: int, action: Callable, prepare: Callable | None = None) -> None:
        """Run the action now or after a countdown on the clock. Anything new replaces a pending countdown."""
        async with stage:
            free()
            forget_start()
            if prepare:
                await prepare()
            if not delay:
                return await action()
            await clock.upload_icon("start", await asyncio.to_thread(start_countdown, delay))
            body = {"icon": "start"}
            if mode() == "an":
                body["rtttl"] = "start:d=32,o=6,b=60:" + ",".join(["a,8p.,p"] * delay)
            await notify("soon", body, delay + 2)
            begin = active["bild"]["until"] - 2
            active["bild"] |= {"until": begin, "total": delay}

            async def later() -> None:
                await asyncio.sleep(begin - 0.1 - time.monotonic())
                async with stage:
                    state["start"] = None
                    try:
                        free()
                        await action()
                    except (ClockError, HTTPException) as e:
                        log.warning("Could not start after the countdown: %s", e)

            state["start"] = asyncio.create_task(later())

    async def clear_light() -> None:
        """The clock draws nothing else while the light is on."""
        if "licht" in active:
            await light_off()
            ended("licht")

    async def light_off() -> None:
        await clock.post("/api/moodlight")

    async def weather_off() -> None:
        await clock.post("/api/settings", json={"OVERLAY": "clear"})

    async def finished() -> None:
        msg = {"text": clock_text("run.done", state["lang"]), "color": "#FF0000", "stack": False, "hold": True}
        if (rtttl := tune(state["ton"])) and mode() == "an":
            msg["rtttl"] = rtttl
        store.data["timer"] = None
        await persistent(lambda: clock.post("/api/notify", json=msg))
        started("bild", "done", None)

    timer = Timer(clock, finished)

    def tune(name: str | None) -> str | None:
        """Complete RTTTL line of a built-in or user-added melody."""
        if name in MELODIES:
            return f"{name}:{MELODIES[name][1]}"
        return next((f"eigene:{m['notes']}" for m in store.data["melodies"] if m["id"] == name), None)

    def awake() -> None:
        if mode() == "aus":
            raise HTTPException(423, "error.sleeping")

    def free() -> None:
        awake()
        if timer.running:
            raise HTTPException(409, "error.timer_running")

    async def send_kept(item: dict) -> None:
        body = {"duration": 10}
        if item["type"] == "bild":
            body["draw"] = [{"db": [0, 0, 32, 8, item["pixels"]]}]
        else:
            body["icon"] = f"k{item['id']}"
        await clock.post("/api/custom", json=body, name=f"bild{item['id']}")

    async def apply_mode(new: str) -> None:
        if new != "an" and store.data["before"] is None:
            s = await clock.get("/api/settings")
            store.data["before"] = {k: s[k] for k in ("ABRI", "BRI")}
            store.save()
        match new:
            case "aus":
                await clock.post("/api/settings", json={"SOUND": False})
                await clock.post("/api/power", json={"power": False})
            case "leise":
                await clock.post(
                    "/api/settings",
                    json={"SOUND": False, "ABRI": False, "BRI": store.data["rules"]["quiet_brightness"]},
                )
                await clock.post("/api/power", json={"power": True})
            case _:
                await clock.post("/api/settings", json={"SOUND": True, **(store.data["before"] or {})})
                await clock.post("/api/power", json={"power": True})
                store.data["before"] = None

    async def tick() -> None:
        stats = await clock.get("/api/stats")
        rebooted = stats["uptime"] < state["uptime"]
        state["uptime"] = stats["uptime"]
        if rebooted:
            clock.icons.clear()
            for item in store.data["kept"]:
                await send_kept(item)
            async with stage:
                ended("bild"), ended("licht")
                if timer.running and (left := int(timer.rest) - 1) >= 5:
                    timer.task.cancel()
                    await asyncio.wait([timer.task])
                    await timer.start(left, timer.minutes_only, timer.total)
        new = mode()
        if new != store.data["mode"] or ((rebooted or state["first"]) and new != "an"):
            await apply_mode(new)
            store.data["mode"] = new
            store.save()
        state["first"] = False
        if (await clock.get("/api/settings"))["VOL"] > store.data["max_volume"]:
            await clock.post("/api/settings", json={"VOL": store.data["max_volume"]})

    async def watcher() -> None:
        try:
            await resume()
        except Exception:
            log.exception("Could not resume")
        while True:
            try:
                await tick()
            except ClockError as e:
                log.info("%s", e)
            except Exception:
                log.exception("Error in the watcher")
            await asyncio.sleep(60)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        tasks = [asyncio.create_task(job()) for job in (clock.seek, watcher)] if watch else []
        yield
        for task in tasks:
            task.cancel()
        if timer.task:
            timer.task.cancel()
        await web.aclose()
        await clock.http.aclose()

    app = FastAPI(title="Pixeluhr", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.tick, app.state.timer, app.state.store, app.state.resume = tick, timer, store, resume

    @app.exception_handler(ClockError)
    async def clock_error(_: Request, e: ClockError):
        return JSONResponse({"detail": str(e)}, 502)

    @app.exception_handler(OSError)
    async def storage_error(_: Request, e: OSError):
        log.error("Could not save: %s", e)
        return JSONResponse({"detail": "error.storage"}, 500)

    def admin(session: Annotated[str | None, Cookie()] = None) -> None:
        if session not in sessions:
            raise HTTPException(401, "error.login")

    @app.get("/api/state")
    async def get_state():
        own = {
            "mode": mode(),
            "volume": min(store.data["volume"], store.data["max_volume"]),
            "max_volume": store.data["max_volume"],
            "melodies": [{"id": k, "icon": i} for k, (i, _) in MELODIES.items()]
            + [{"id": m["id"], "icon": "music", "name": m["name"], "own": True} for m in store.data["melodies"]],
            "kept": store.data["kept"],
        }
        try:
            s, stats = await clock.get("/api/settings"), await clock.get("/api/stats")
        except ClockError as e:
            return own | {"online": False, "error": str(e)}
        return own | {
            "online": True,
            "battery": stats["bat"],
            "wifi": stats["wifi_signal"],
            "design": s["TMODE"],
            "brightness": s["BRI"],
            "auto_brightness": s["ABRI"],
            "overlay": s.get("OVERLAY", "clear"),
            "screens": {k: s[k] for k in ("TIM", "DAT", "TEMP", "HUM", "BAT")},
        }

    @app.get("/api/live")
    async def live(screen: bool = False):
        """Only asks the clock if the live picture is wanted."""
        return {"screen": await clock.screen() if screen else None, "running": running(), "mode": mode()}

    @app.post("/api/message")
    async def message(m: Message):
        if not (text := readable(m.text)):
            raise HTTPException(422, "error.emoji")
        body = {"text": text, "color": m.color, "rainbow": m.rainbow and m.style == "normal"}
        match m.style:
            case "blinken":
                body["blinkText"] = 500
            case "pulsieren":
                body["fadeText"] = 1500
            case "verlauf":
                body["gradient"] = [m.color, m.color2]
        body["scrollSpeed"] = percent = {"langsam": 60, "normal": 100, "schnell": 170}[m.speed]
        if m.effect:
            body["effect"] = m.effect
        if (rtttl := tune(m.melody)) and mode() == "an":
            body["rtttl"] = rtttl
        # Let long texts scroll through completely at least once
        length = max(m.seconds, len(text) * 100 // (3 * percent) + 3) if m.seconds else None
        await launch(m.delay, lambda: notify("text", body, length))

    @app.post("/api/show")
    async def show(s: Show):
        awake()
        if s.keep:
            return await keep({"type": "bild", "pixels": s.pixels})
        body = {"draw": [{"db": [0, 0, 32, 8, s.pixels]}]}
        await launch(s.delay, lambda: notify("image", body, s.seconds))

    async def keep(item: dict, data: bytes | None = None):
        if len(store.data["kept"]) >= 8:
            raise HTTPException(409, "error.kept_full")
        item["id"] = secrets.token_hex(4)
        if data:
            item["size"] = -(-len(data) // 4096) * 4096  # the clock uses whole 4 KB blocks
            if (
                item["size"] + sum(k.get("size", 8192) for k in store.data["kept"] if k["type"] == "clip")
                > KEPT_SPACE
            ):
                raise HTTPException(409, "error.no_space")
            await clock.upload_icon(f"k{item['id']}", data)
        await send_kept(item)
        store.data["kept"].append(item)
        store.save()

    @app.delete("/api/kept/{item_id}")
    async def unkeep(item_id: str):
        item = next((k for k in store.data["kept"] if k["id"] == item_id), None)
        if not item:
            raise HTTPException(404, "error.not_found")
        await clock.post("/api/custom", name=f"bild{item_id}")
        if item["type"] == "clip":
            with contextlib.suppress(ClockError):
                await clock.delete_icon(f"k{item_id}")
        store.data["kept"].remove(item)
        store.save()

    @app.get("/api/drawings")
    async def drawings():
        return store.data["drawings"]

    @app.post("/api/drawings")
    async def save_drawing(s: Show):
        if len(store.data["drawings"]) >= 200:
            raise HTTPException(409, "error.gallery_full")
        d = {"id": secrets.token_hex(4), "pixels": s.pixels}
        store.data["drawings"].insert(0, d)
        store.save()
        return d

    @app.delete("/api/drawings/{item_id}")
    async def delete_drawing(item_id: str):
        store.data["drawings"] = [d for d in store.data["drawings"] if d["id"] != item_id]
        store.save()

    async def icon_data(icon_id: int) -> bytes:
        if ("i", icon_id) not in cache:
            try:
                r = await web.get(f"{LAMETRIC}/content/apps/icon_thumbs/{icon_id}")
                r.raise_for_status()
            except httpx.HTTPError as e:
                raise HTTPException(502, "error.library_offline") from e
            if len(r.content) > 200_000 or not r.headers.get("content-type", "").startswith("image/"):
                raise HTTPException(502, "error.unsuitable")
            if len(cache) > 1500:
                cache.clear()
            cache["i", icon_id] = (r.content, r.headers["content-type"])
        return cache["i", icon_id][0]

    @app.get("/api/library")
    async def library(category: Annotated[str, Field(pattern=r"^[a-z_]{1,40}$")] = "popular", page: int = 1):
        if own := {"voll": SCENES, "video": PROPS}.get(category):
            return [{"id": k} for k in own] if page == 1 else []
        key = ("l", category, page)
        if key not in cache:
            try:
                r = await web.get(
                    f"{LAMETRIC}/api/v1/dev/preloadicons",
                    params={"page": page, "category": category, "search": "", "count": 60},
                )
                r.raise_for_status()
                icons = r.json()["icons"]
            except (httpx.HTTPError, KeyError, ValueError) as e:
                raise HTTPException(502, "error.library_offline") from e
            cache[key] = [{"id": i["id"], "name": i["name"]} for i in icons if i["type"] == 1]
        return cache[key]

    @app.get("/api/library/{icon_id}")
    async def library_icon(icon_id: int | Literal[tuple(ANIMATIONS)]):
        if isinstance(icon_id, str):
            return Response(await asyncio.to_thread(render, icon_id), media_type="image/gif")
        content = await icon_data(icon_id)
        return Response(content, media_type=cache["i", icon_id][1], headers={"Cache-Control": "max-age=604800"})

    @app.post("/api/clip")
    async def clip(c: Clip):
        awake() if c.keep else free()
        try:
            if isinstance(c.id, str):
                data = await asyncio.to_thread(render, c.id)
            else:
                data = await asyncio.to_thread(gifs.convert, await icon_data(c.id), c.layout)
        except (OSError, ValueError) as e:
            raise HTTPException(502, "error.unsuitable") from e
        if c.keep:
            return await keep({"type": "clip", "icon": c.id}, data)

        async def prepare() -> None:
            if clock.icons.get(f"clip{state['slot']}") != data:
                state["slot"] ^= 1  # never overwrite the file that is playing
            await clock.upload_icon(f"clip{state['slot']}", data)

        length = ONCE.get(c.id, c.seconds) if c.seconds else None
        await launch(c.delay, lambda: notify("clip", {"icon": f"clip{state['slot']}"}, length), prepare)

    @app.post("/api/effect")
    async def effect(e: Effect):
        await launch(e.delay, lambda: notify("effect", {"effect": e.name}, e.seconds))

    @app.post("/api/overlay")
    async def overlay(o: Overlay):
        async def action() -> None:
            if o.name == "clear":
                await weather_off()
                ended("wetter")
            else:
                await clear_light()
                if o.delay:
                    await clock.post("/api/notify/dismiss")  # clear the countdown
                    ended("bild")
                await clock.post("/api/settings", json={"OVERLAY": o.name})
                started("wetter", "weather", o.seconds, weather_off)

        await launch(0 if o.name == "clear" else o.delay, action)

    @app.post("/api/mood")
    async def mood(m: Mood):
        async def action() -> None:
            if m.color:
                await clock.post("/api/moodlight", json={"color": m.color, "brightness": m.brightness})
                started("licht", "light", m.seconds, light_off)
            else:
                await light_off()
                ended("licht")

        await launch(m.delay if m.color else 0, action)

    @app.post("/api/stop")
    async def stop():
        async with stage:
            forget_start()
            if timer.running:
                await stop_timer_now()
            else:
                await clock.post("/api/notify/dismiss")
            await light_off()
            if "wetter" in active:
                await weather_off()
            for slot in list(active):
                ended(slot)

    async def stop_timer_now() -> None:
        store.data["timer"] = None
        store.save()
        await timer.cancel()

    @app.post("/api/melody/{name}")
    async def melody(name: str):
        if not (rtttl := tune(name)):
            raise HTTPException(404, "error.melody_unknown")
        if mode() != "an":
            raise HTTPException(423, "error.quiet")
        await clock.post("/api/rtttl", content=rtttl)

    @app.post("/api/clock")
    async def clock_settings(c: ClockSettings, session: Annotated[str | None, Cookie()] = None):
        body = {}
        if c.design is not None:
            body["TMODE"] = c.design
        if c.color:
            body["TIME_COL"] = c.color
        if c.volume is not None:
            store.data["volume"] = body["VOL"] = min(c.volume, store.data["max_volume"])
            store.save()
        if c.brightness is not None or c.auto_brightness is not None:
            admin(session)
            if mode() != "an":
                raise HTTPException(423, "error.quiet")
            if c.auto_brightness is not None:
                body["ABRI"] = c.auto_brightness
            if c.brightness is not None:
                body |= {"ABRI": False, "BRI": c.brightness}
        if body:
            await clock.post("/api/settings", json=body)

    @app.post("/api/screens", dependencies=[Depends(awake)])
    async def screens(s: Screens):
        if not any(s.model_dump().values()):
            raise HTTPException(422, "error.one_screen")
        want = s.model_dump()
        await clock.post("/api/settings", json=want)  # survives a restart
        on = [k for k in SCREENS if want[k]]
        await clock.post(  # takes effect at once
            "/api/apps",
            json=[{"name": SCREENS[k], "show": False} for k in SCREENS if not want[k]]
            + [{"name": SCREENS[k], "show": True, "pos": i} for i, k in enumerate(on)],
        )

    @app.post("/api/timer")
    async def start_timer(t: TimerIn, request: Request):
        if t.melody and not tune(t.melody):
            raise HTTPException(404, "error.melody_unknown")
        async with stage:
            awake()
            forget_start()
            await clear_light()
            if "wetter" in active or (await clock.get("/api/settings")).get("OVERLAY", "clear") != "clear":
                await weather_off()
                ended("wetter")
            await timer.start(t.seconds, t.minutes_only)
            ended("bild")
            t.lang = t.lang or ("de" if request.headers.get("accept-language", "").lower().startswith("de") else "en")
            state["ton"], state["lang"] = t.melody, t.lang
            store.data["timer"] = t.model_dump() | {"end": time.time() + timer.rest, "total": t.seconds}
            store.save()

    @app.delete("/api/timer")
    async def stop_timer():
        async with stage:
            await stop_timer_now()

    @app.get("/api/admin")
    async def admin_state(session: Annotated[str | None, Cookie()] = None):
        out = {"setup": not store.data["password"], "open": session in sessions}
        if out["open"]:
            out |= {k: store.data[k] for k in ("max_volume", "rules")}
        return out

    @app.post("/api/admin/login")
    async def login(p: Password, response: Response):
        if time.monotonic() < state["locked"]:
            raise HTTPException(429, "error.attempts")
        if not store.data["password"]:
            store.set_password(p.password)
        elif not await asyncio.to_thread(store.check_password, p.password):
            state["fails"] += 1
            if state["fails"] >= 5:
                state["fails"], state["locked"] = 0, time.monotonic() + 60
            raise HTTPException(403, "error.password")
        state["fails"] = 0
        token = secrets.token_urlsafe(32)
        sessions.add(token)
        response.set_cookie("session", token, httponly=True, samesite="strict", max_age=1800)

    @app.post("/api/admin/logout")
    async def logout(session: Annotated[str | None, Cookie()] = None):
        sessions.discard(session)

    @app.post("/api/admin", dependencies=[Depends(admin)])
    async def save_admin(a: Admin):
        store.data |= a.model_dump()
        store.data["volume"] = min(store.data["volume"], a.max_volume)
        store.save()
        with contextlib.suppress(ClockError):  # otherwise the watcher catches up
            await tick()

    @app.get("/api/admin/clock", dependencies=[Depends(admin)])
    async def clock_access(search: bool = False):
        if search:
            clock.wanted.set()
        user = (store.data["clock_auth"] or [os.environ.get("CLOCK_USER", "")])[0]
        return {
            "id": clock.id,
            "address": clock.address,
            "fixed": clock.fixed,
            "user": user,
            "searching": clock.wanted.is_set(),
            "found": [{"id": k, "url": v} for k, v in sorted(clock.found.items())],
        }

    @app.post("/api/admin/clock", dependencies=[Depends(admin)])
    async def save_clock_access(a: ClockAccess):
        old_auth = store.data["clock_auth"] or [
            os.environ.get("CLOCK_USER", ""),
            os.environ.get("CLOCK_PASSWORD", ""),
        ]
        old_clock = clock.id, clock.address
        new_auth = [a.user, old_auth[1] if a.password is None else a.password] if a.user else ["", ""]
        if a.id and a.id != clock.id and (clock.fixed or a.id not in clock.found):
            raise HTTPException(404, "error.clock_missing")
        async with stage:
            if timer.running and a.id and a.id != clock.id:
                raise HTTPException(409, "error.timer_running")
            if a.id and a.id != clock.id:
                forget_start()
                clock.bind(a.id, clock.found[a.id])
            clock.set_auth(*new_auth)
            try:
                await clock.get("/api/stats")
            except ClockError as e:
                clock.set_auth(*old_auth)
                if old_clock[0] != clock.id:
                    clock.bind(*old_clock)
                if isinstance(e, ClockLocked):
                    raise HTTPException(422, "error.credentials") from e
                raise
            store.data["clock_auth"] = new_auth
            if old_clock[0] != clock.id:
                for slot in list(active):
                    ended(slot)
                state["uptime"], state["first"] = 0, True
            store.save()

    @app.post("/api/admin/melodies", dependencies=[Depends(admin)])
    async def add_melody(m: OwnMelody):
        # "Name:d=4,o=5,b=100:c,e,g" or without a name
        found = re.search(r"((?:[dob]=\d+,?)+):([a-g0-9#._,p]+)$", re.sub(r"\s", "", m.notes).lower())
        if not found:
            raise HTTPException(422, "error.no_rtttl")
        if len(store.data["melodies"]) >= 30:
            raise HTTPException(409, "error.melodies_full")
        store.data["melodies"].append(
            {"id": secrets.token_hex(4), "name": m.name, "notes": f"{found[1].rstrip(',')}:{found[2]}"}
        )
        store.save()

    @app.delete("/api/admin/melodies/{item_id}", dependencies=[Depends(admin)])
    async def delete_melody(item_id: str):
        store.data["melodies"] = [m for m in store.data["melodies"] if m["id"] != item_id]
        store.save()

    @app.middleware("http")
    async def fresh_files(request: Request, call_next):
        """Browsers must never keep using old page files after an update."""
        response = await call_next(request)
        if not request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    app.mount("/", StaticFiles(directory=ROOT / "static", html=True))
    return app
