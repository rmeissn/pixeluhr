import asyncio
import base64
import io
import itertools
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageChops, ImageSequence

from app import gifs
from app.animations import ANIMATIONS, render
from app.clock import Clock, ClockError
from app.main import MELODIES, create_app
from app.scenes import SCENES
from app.store import DEFAULTS, mode_at
from tools.previews import EFFECTS

ROOT = Path(__file__).parent.parent


class FakeClock:
    def __init__(self):
        self.calls, self.uptime, self.fail = [], 100, 0
        self.settings = {"TMODE": 1, "BRI": 50, "ABRI": True, "VOL": 25, "OVERLAY": "clear", "SOUND": True}
        self.settings |= dict.fromkeys(("TIM", "DAT", "TEMP", "HUM", "BAT"), True)

    def __call__(self, r: httpx.Request) -> httpx.Response:
        if self.fail:
            self.fail -= 1
            raise httpx.ConnectError("gone")
        if r.method == "GET":
            return httpx.Response(
                200,
                json={
                    "/api/settings": self.settings,
                    "/api/screen": [0] * 256,
                    "/api/stats": {"uptime": self.uptime, "bat": 80, "wifi_signal": -60},
                }[r.url.path],
            )
        body = r.read()
        is_json = r.headers.get("content-type") == "application/json"
        data = json.loads(body) if is_json else body
        self.calls.append((r.method, r.url.path, data))
        if r.url.path == "/api/settings":
            self.settings |= data
        return httpx.Response(200)

    def last(self, path):
        return [d for _, p, d in self.calls if p == path][-1]


@pytest.fixture
def env(tmp_path):
    fake = FakeClock()
    app = create_app(Clock("http://clock", httpx.MockTransport(fake)), tmp_path, watch=False)
    with TestClient(app) as c:
        yield c, fake, app


def rules(**kw):
    return json.loads(json.dumps(DEFAULTS["rules"])) | {"enabled": True} | kw


@pytest.mark.parametrize(
    "when,want",
    [
        ("2026-12-28T19:59", "an"),
        ("2026-12-28T20:00", "leise"),
        ("2026-12-28T21:00", "aus"),
        ("2026-12-29T06:29", "aus"),
        ("2026-12-29T06:30", "an"),
        ("2027-01-01T20:30", "an"),
        ("2027-01-01T21:30", "leise"),
        ("2027-01-02T07:00", "aus"),
        ("2027-01-02T08:00", "an"),
        ("2027-01-03T20:30", "leise"),
    ],
)
def test_quiet_hours(when, want):
    assert mode_at(datetime.fromisoformat(when), rules()) == want


def test_quiet_hours_after_midnight():
    r = rules(ende={"leise": "22:00", "aus": "00:30", "an": "09:00"})
    for when, want in (("2027-01-01T23:59", "leise"), ("2027-01-02T00:15", "leise"), ("2027-01-02T00:30", "aus")):
        assert mode_at(datetime.fromisoformat(when), r) == want


def test_countdown_gif():
    data = gifs.countdown(600, 600, 600)
    im = Image.open(io.BytesIO(data))
    frames = [f.convert("RGB").tobytes() for f in ImageSequence.Iterator(im)]
    assert im.size == (32, 8) and im.n_frames == 650 and len(set(frames)) == 601  # a different frame every second
    assert len(data) < 70_000


def test_convert_keeps_the_picture():
    src = Image.new("RGB", (8, 8), (255, 0, 0))
    buf = io.BytesIO()
    src.save(buf, "GIF")
    out = Image.open(io.BytesIO(gifs.convert(buf.getvalue()))).convert("RGB")
    assert out.getpixel((0, 0)) == (0, 0, 0) and out.getpixel((15, 4)) == (255, 0, 0)


def test_show_keep_reboot(env):
    c, fake, app = env
    px = [255] * 256
    assert c.post("/api/show", json={"pixels": px}).status_code == 200
    assert fake.last("/api/notify")["draw"][0]["db"][4] == px
    assert c.post("/api/show", json={"pixels": px, "keep": True}).status_code == 200
    c.portal.call(app.state.tick)
    fake.uptime, before = 3, len(fake.calls)
    c.portal.call(app.state.tick)
    assert any(p == "/api/custom" for _, p, _ in fake.calls[before:])
    item = c.get("/api/state").json()["kept"][0]
    assert c.delete(f"/api/kept/{item['id']}").status_code == 200
    assert c.get("/api/state").json()["kept"] == []
    assert c.post("/api/show", json={"pixels": [1]}).status_code == 422


def test_duration_and_stop(env):
    c, fake, _ = env
    c.post("/api/effect", json={"name": "Matrix", "seconds": 60})
    assert fake.last("/api/notify") == {"effect": "Matrix", "duration": 60, "stack": False}
    assert (r := c.get("/api/live").json()["running"][0])["label"] == "effect" and 59 < r["rest"] <= 60 == r["total"]
    c.post("/api/effect", json={"name": "Matrix", "seconds": None})
    assert fake.last("/api/notify")["hold"] is True
    c.post("/api/overlay", json={"name": "snow", "seconds": None})
    assert len(c.get("/api/live").json()["running"]) == 2
    c.post("/api/stop")
    assert c.get("/api/live").json()["running"] == [] and fake.settings["OVERLAY"] == "clear"


def test_screens_without_reboot(env):
    c, fake, _ = env
    r = c.post("/api/screens", json={"TIM": True, "DAT": True, "TEMP": False, "HUM": False, "BAT": False})
    assert r.status_code == 200 and fake.settings["DAT"] is True and fake.settings["BAT"] is False
    assert {"name": "Date", "show": True, "pos": 1} in fake.last("/api/apps")
    assert not any(p == "/api/reboot" for _, p, _ in fake.calls)
    none = dict.fromkeys(("TIM", "DAT", "TEMP", "HUM", "BAT"), False)
    assert c.post("/api/screens", json=none).status_code == 422


def test_melodies_are_valid():
    for name, (_, notes) in MELODIES.items():
        head, tune = notes.split(":")
        assert re.fullmatch(r"d=(4|8|16|32),o=[4-7],b=\d{2,3}", head), name
        for n in tune.split(","):
            assert re.fullmatch(r"(1|2|4|8|16|32)?([acdfg]#?|[be]|p)\.?[4-7]?", n), (name, n)


def test_clock_password():
    seen = []

    def clock(r):
        seen.append(r.headers.get("authorization"))
        return httpx.Response(200 if seen[-1] else 401, json={})

    asyncio.run(Clock("http://clock", httpx.MockTransport(clock), ("child", "secret")).get("/api/stats"))
    assert seen[0].startswith("Basic ")
    with pytest.raises(ClockError, match="error.clock_locked"):
        asyncio.run(Clock("http://clock", httpx.MockTransport(clock)).get("/api/stats"))


def test_own_melody_and_brightness_need_parents(env):
    c, fake, _ = env
    song = {"name": "Test", "notes": "Song: d=4, o=5, b=100: C, 8e, 2g."}
    assert c.post("/api/admin/melodies", json=song).status_code == 401
    assert c.post("/api/clock", json={"brightness": 99}).status_code == 401
    c.post("/api/admin/login", json={"password": "secret"})
    assert c.post("/api/clock", json={"brightness": 99}).status_code == 200 and fake.settings["BRI"] == 99
    assert c.post("/api/admin/melodies", json=song).status_code == 200
    assert c.post("/api/admin/melodies", json={"name": "x", "notes": "nonsense"}).status_code == 422
    own = c.get("/api/state").json()["melodies"][-1]
    c.post(f"/api/melody/{own['id']}")
    assert fake.last("/api/rtttl") == b"eigene:d=4,o=5,b=100:c,8e,2g."
    c.delete(f"/api/admin/melodies/{own['id']}")
    assert c.post(f"/api/melody/{own['id']}").status_code == 404


@pytest.mark.parametrize("name", ANIMATIONS)
def test_scenes_fill_the_clock(name):
    data = render(name)
    assert len(data) < 40_000
    with Image.open(io.BytesIO(data)) as im:
        assert im.size == (32, 8)
        seen = Image.new("L", im.size)
        for fr in ImageSequence.Iterator(im):
            seen = ImageChops.lighter(seen, fr.convert("L"))
    left, top, right, bottom = seen.point(lambda v: 255 * (v > 15)).getbbox()
    assert left <= 1 and right >= 31 and top <= 1 and bottom == 8


@pytest.mark.parametrize("layout,columns", [("einzeln", 8), ("viermal", 32)])
def test_small_clips_fill(layout, columns):
    out = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(out, "GIF")
    with Image.open(io.BytesIO(gifs.convert(out.getvalue(), layout))) as im:
        assert sum(im.convert("RGB").getpixel((x, 4))[0] > 200 for x in range(32)) == columns
    with Image.open(io.BytesIO(gifs.convert(out.getvalue(), "lauf"))) as im:
        assert im.n_frames == 40


def test_show_scene(env):
    c, fake, _ = env
    assert c.get("/api/library?category=voll").json()[0]["id"] in SCENES
    assert c.get("/api/library/feuer").headers["content-type"] == "image/gif"
    assert c.get("/api/library/nonsense").status_code == 422
    assert c.post("/api/clip", json={"id": "feuer"}).status_code == 200
    assert "icon" in fake.last("/api/notify")


def test_timer_replaces_everything(env):
    c, fake, _ = env
    c.post("/api/clip", json={"id": "feuer", "seconds": None})
    assert fake.last("/api/notify")["hold"]
    c.post("/api/overlay", json={"name": "snow", "seconds": None})
    c.post("/api/mood", json={"color": "#FF0000", "seconds": None})
    assert c.post("/api/timer", json={"seconds": 60}).status_code == 200
    assert fake.last("/api/notify")["icon"] == "timer0" and fake.last("/api/notify")["stack"] is False
    assert fake.settings["OVERLAY"] == "clear" and fake.last("/api/moodlight") == b""
    assert [r["label"] for r in c.get("/api/live").json()["running"]] == ["timer"]
    assert c.post("/api/overlay", json={"name": "snow"}).status_code == 409


def test_timer_minutes_only():
    full = gifs.timer_frame
    assert full(600, 600, True) == full(599, 600, True) != full(600, 600)
    assert full(540, 600, True) != full(541, 600, True)
    assert full(60, 600, True) == full(60, 600)
    assert full(5999, 5999, True)


@pytest.mark.parametrize("melody", [None, "burg"])
def test_timer_final_sound(env, melody):
    c, fake, app = env
    assert c.post("/api/timer", json={"seconds": 5, "melody": "nonsense"}).status_code == 404
    app.state.timer.FIRST = 5
    c.post("/api/timer", json={"seconds": 5, "melody": melody, "minutes_only": True})
    c.portal.call(lambda: app.state.timer.task)
    end = fake.last("/api/notify")
    assert end["text"] == "Done!" and end.get("rtttl", "").startswith("burg:") is (melody is not None)


def test_melodies_readable_and_in_range():
    for _, notes in MELODIES.values():
        head, body = notes.split(":")
        assert re.fullmatch(r"d=\d+,o=[56],b=\d+", head)
        assert all(re.fullmatch(r"(1|2|4|8|16|32)?[a-gp]#?\.?[4-7]?", n) for n in body.split(","))
        assert len(notes) < 1500


def test_melodies_have_no_merged_notes():
    for name, (_, notes) in MELODIES.items():
        head, body = notes.split(":")
        octave = re.search(r"o=(\d)", head)[1]
        parts = [re.fullmatch(r"\d*([a-gp]#?)\.?(\d?)", n) for n in body.split(",")]
        tones = [m[1] + (m[2] or octave) for m in parts]
        assert not [x for x, y in itertools.pairwise(tones) if x == y and x[0] != "p"], name
        assert all("5" <= x[-1] <= "7" for x in tones), name


def test_live_asks_the_clock_only_on_demand(tmp_path):
    asked = []
    fake = FakeClock()

    def spy(r):
        asked.append(r.url.path)
        return fake(r)

    with TestClient(create_app(Clock("http://clock", httpx.MockTransport(spy)), tmp_path, watch=False)) as c:
        assert c.get("/api/live").json() == {"screen": None, "running": [], "mode": "an"}
        assert asked == []
        assert len(c.get("/api/live?screen=1").json()["screen"]) == 256
        assert asked == ["/api/screen"]


def test_page_files_always_fresh(env):
    c, _, _ = env
    for path in ("/", "/app.js?v=11", "/app.css?v=11"):
        r = c.get(path)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    assert "cache-control" not in c.get("/api/live").headers


def test_two_timers_at_once_only_one_stays(env):
    c, fake, _ = env
    with ThreadPoolExecutor() as pool:
        list(pool.map(lambda s: c.post("/api/timer", json={"seconds": s}), (5, 60)))
    rest = c.get("/api/live").json()["running"][0]["total"]
    time.sleep(6)
    done = [d for _, p, d in fake.calls if p == "/api/notify" and "text" in d]
    assert len(done) == (rest == 5)


def test_light_gives_way(env):
    c, fake, _ = env
    for path, body in (("effect", {"name": "Matrix"}), ("overlay", {"name": "snow"})):
        c.post("/api/mood", json={"color": "#FF0000", "seconds": None})
        c.post(f"/api/{path}", json=body)
        assert fake.last("/api/moodlight") == b""
        assert "light" not in [r["label"] for r in c.get("/api/live").json()["running"]]


def test_quiet_and_off_after_midnight():
    late = {"leise": "00:30", "aus": "01:00", "an": "09:00"}
    r = rules(ende=late)
    got = [mode_at(datetime.fromisoformat(f"2026-12-{d}"), r) for d in (
        "25T15:00", "25T23:00", "26T00:40", "26T02:00", "26T10:00", "26T20:00", "27T08:59", "27T12:00")]  # fmt: skip
    assert got == ["an", "an", "leise", "aus", "an", "an", "aus", "an"]


def test_timer_survives_dropouts_and_done_can_be_stopped(env):
    c, fake, app = env
    timer = app.state.timer
    timer.FIRST, timer.LEAD, timer.RETRY = 2, 1, 1
    c.post("/api/timer", json={"seconds": 8})
    fake.fail = 1
    c.portal.call(lambda: timer.task)
    icons = [d.get("icon") for _, p, d in fake.calls if p == "/api/notify"]
    assert icons == ["timer0", "timer1", None]
    assert c.get("/api/live").json()["running"][0]["label"] == "done"
    c.post("/api/stop")
    assert fake.calls[-2][1] == "/api/notify/dismiss" and c.get("/api/live").json()["running"] == []


def test_server_restart(tmp_path):
    fake = FakeClock()
    make = lambda: create_app(Clock("http://clock", httpx.MockTransport(fake)), tmp_path, watch=False)
    always = {"leise": "00:00", "aus": "23:58", "an": "23:59"}
    app = make()
    with TestClient(app) as c:
        c.post("/api/effect", json={"name": "Matrix", "seconds": None})
        c.post("/api/overlay", json={"name": "snow", "seconds": 100})
        app.state.store.data["rules"] = rules(woche=always, ende=always)
        c.portal.call(app.state.tick)
        assert fake.settings["BRI"] == 10 and fake.settings["ABRI"] is False
    app = make()
    with TestClient(app) as c:
        c.portal.call(app.state.resume)
        assert [r["label"] for r in c.get("/api/live").json()["running"]] == ["effect", "weather"]
        c.portal.call(app.state.tick)
        c.post("/api/timer", json={"seconds": 60})
    app = make()
    with TestClient(app) as c:
        c.portal.call(app.state.resume)
        run = c.get("/api/live").json()["running"]
        assert run[0]["label"] == "timer" and run[0]["total"] == 60 and 55 < run[0]["rest"] < 60
        app.state.store.data["rules"]["enabled"] = False
        c.portal.call(app.state.tick)
        assert fake.settings["BRI"] == 50 and fake.settings["ABRI"] is True


def test_clock_gone(env):
    c, fake, _ = env
    fake.fail = 1
    s = c.get("/api/state").json()
    assert s["online"] is False and s["error"] == "error.offline" and len(s["melodies"]) >= 16
    assert c.get("/api/state").json()["online"] is True


def test_emoji_and_iphone_characters(env):
    c, fake, _ = env
    assert c.post("/api/message", json={"text": "😀🎉"}).status_code == 422
    c.post("/api/message", json={"text": "It’s „good“ – Jörg? 😀 5 €…"})
    assert fake.last("/api/notify")["text"] == 'It\'s "good" - Jörg? 5 €...'


def test_clock_storage_stays_free(env):
    c, _, _ = env
    codes = [c.post("/api/clip", json={"id": n, "keep": True}).status_code for n in ("lavalampe", "skater", "drache")]
    assert codes == [200, 200, 409]


def test_start_with_countdown(env):
    c, fake, _ = env
    assert c.post("/api/effect", json={"name": "Matrix", "delay": 3}).status_code == 200
    first = fake.last("/api/notify")
    assert first["icon"] == "start" and first["rtttl"].count("a") == 3 + 1  # 3 beeps and the a in "start"
    run = c.get("/api/live").json()["running"][0]
    assert run["label"] == "soon" and 2 < run["rest"] <= 3
    time.sleep(3.2)
    assert fake.last("/api/notify")["effect"] == "Matrix"
    c.post("/api/effect", json={"name": "Radar", "delay": 3})
    c.post("/api/stop")
    time.sleep(3.2)
    assert fake.last("/api/notify")["icon"] == "start"  # Radar never came


def test_styled_text(env):
    c, fake, _ = env
    c.post(
        "/api/message",
        json={"text": "Hi", "style": "verlauf", "color": "#FF0000", "color2": "#0000FF", "speed": "schnell"},
    )
    n = fake.last("/api/notify")
    assert n["gradient"] == ["#FF0000", "#0000FF"] and n["scrollSpeed"] == 170
    c.post("/api/message", json={"text": "Hi", "style": "blinken", "rainbow": True, "effect": "Matrix"})
    n = fake.last("/api/notify")
    assert n["blinkText"] == 500 and n["rainbow"] is False and n["effect"] == "Matrix"


def test_bomb_plays_once(env):
    c, fake, _ = env
    c.post("/api/clip", json={"id": "bombe", "seconds": 60})
    assert fake.last("/api/notify")["duration"] == 13


def test_clock_is_searched_remembered_and_found_again():
    net, bound = {}, []

    def handler(r):
        if r.url.host != net.get("awtrix_a", "").removeprefix("http://"):
            raise httpx.ConnectError("gone")
        return httpx.Response(200, json={"ok": 1})

    async def fake_scan(report):
        await asyncio.sleep(0.01)
        for k, v in net.items():
            report(k, v)

    async def go():
        clock = Clock("", httpx.MockTransport(handler), on_bound=lambda *a: bound.append(a), scan=fake_scan)
        task = asyncio.create_task(clock.seek())
        with pytest.raises(ClockError, match="error.searching"):
            await clock.get("/api/stats")
        net["awtrix_a"] = "http://10.0.0.1"
        await asyncio.sleep(1.2)
        await clock.get("/api/stats")
        net["awtrix_b"] = "http://10.0.0.9"  # a second clock must not interfere
        net["awtrix_a"] = "http://10.0.0.2"
        with pytest.raises(ClockError, match="error.offline"):
            await clock.get("/api/stats")
        await asyncio.sleep(0.1)
        await clock.get("/api/stats")
        assert bound == [("awtrix_a", "http://10.0.0.1"), ("awtrix_a", "http://10.0.0.2")]
        assert set(clock.found) == {"awtrix_a", "awtrix_b"} and not clock.wanted.is_set()
        task.cancel()

    asyncio.run(go())


def test_login_and_clock_choice_need_parents(tmp_path):
    need = "Basic " + base64.b64encode(b"dad:secret").decode()
    fake = FakeClock()

    def handler(r):
        return fake(r) if r.headers.get("authorization") == need or r.url.host == "b" else httpx.Response(401)

    clock = Clock("", httpx.MockTransport(handler), known=("awtrix_a", "http://a"))
    clock.found = {"awtrix_a": "http://a", "awtrix_b": "http://b"}
    with TestClient(create_app(clock, tmp_path, watch=False)) as c:
        assert c.get("/api/state").json()["error"] == "error.clock_locked"
        assert c.get("/api/admin/clock").status_code == 401
        c.post("/api/admin/login", json={"password": "parents"})
        assert c.post("/api/admin/clock", json={"user": "dad", "password": "wrong"}).status_code == 422
        assert c.post("/api/admin/clock", json={"user": "dad", "password": "secret"}).status_code == 200
        assert c.get("/api/state").json()["online"] is True
        info = c.get("/api/admin/clock").json()
        assert info["user"] == "dad" and "secret" not in str(info) and len(info["found"]) == 2
        assert c.post("/api/admin/clock", json={"id": "awtrix_x"}).status_code == 404
        assert c.post("/api/admin/clock", json={"id": "awtrix_b", "user": ""}).status_code == 200
        assert clock.address == "http://b"


def test_light_goes_off_by_itself(env):
    c, fake, _ = env
    c.post("/api/mood", json={"color": "#ff0000", "seconds": 1})
    time.sleep(1.4)
    assert fake.last("/api/moodlight") == b"" and c.get("/api/live").json()["running"] == []


def test_parents(env):
    c, fake, _ = env
    new = {"max_volume": 8, "rules": rules()}
    assert c.post("/api/admin", json=new).status_code == 401
    assert c.post("/api/admin/login", json={"password": "secret"}).status_code == 200
    assert c.post("/api/admin", json=new).status_code == 200
    assert fake.settings["VOL"] == 8
    c.post("/api/clock", json={"volume": 30})
    assert fake.settings["VOL"] == 8
    c.post("/api/admin/logout")
    assert c.post("/api/admin", json=new).status_code == 401
    assert c.post("/api/admin/login", json={"password": "wrong"}).status_code == 403


def test_off_at_night_and_back_in_the_morning(env):
    c, fake, app = env
    always = {"leise": "00:00", "aus": "00:00", "an": "23:59"}
    app.state.store.data["rules"] = rules(woche=always, ende=always)
    c.portal.call(app.state.tick)
    assert fake.last("/api/power") == {"power": False} and fake.settings["SOUND"] is False
    assert c.post("/api/message", json={"text": "Hi"}).status_code == 423
    assert c.post("/api/melody/sieg").status_code == 423
    app.state.store.data["rules"]["enabled"] = False
    c.portal.call(app.state.tick)
    assert fake.last("/api/power") == {"power": True} and fake.settings["SOUND"] is True


def test_timer(env):
    c, fake, app = env
    app.state.timer.LEAD = 1
    app.state.timer.FIRST = 3
    assert c.post("/api/timer", json={"seconds": 5}).status_code == 200
    assert c.post("/api/message", json={"text": "Hi"}).status_code == 409
    c.portal.call(lambda: app.state.timer.task)
    icons = [d.get("icon") for _, p, d in fake.calls if p == "/api/notify"]
    assert icons == ["timer0", "timer1", None]
    assert fake.last("/api/notify")["text"] == "Done!"
    uploads = lambda: sum(p == "/edit" for _, p, _ in fake.calls)
    before = uploads()
    c.post("/api/timer", json={"seconds": 5})
    assert uploads() == before, "the same timer must not write to flash again"
    c.delete("/api/timer")
    assert c.get("/api/live").json()["running"] == []


def test_every_effect_has_its_own_preview():
    line = next(x for x in (ROOT / "static/app.js").read_text().splitlines() if x.startswith("const FX"))
    names = set(re.findall(r'(\w+): "', line))
    assert len(names) == 19
    assert names == set(EFFECTS) == {p.stem for p in (ROOT / "static/fx").glob("*.gif")}


def texts(lang):
    return json.loads((ROOT / f"static/i18n/{lang}.json").read_text())


def test_translations_are_complete():
    en, de = texts("en"), texts("de")
    assert list(en) == list(de)
    for key in en:
        assert en[key].strip() and de[key].strip(), key
        assert set(re.findall(r"{\w+}", en[key])) == set(re.findall(r"{\w+}", de[key])), key


def test_every_text_exists():
    en = texts("en")
    js, page = (ROOT / "static/app.js").read_text(), (ROOT / "static/index.html").read_text()
    server = "".join(p.read_text() for p in (ROOT / "app").glob("*.py"))
    prefixes = {k.split(".")[0] for k in en if "." in k}
    used = {k for k in re.findall(r'"([a-z]+\.[A-Za-z0-9_.]+)"', js) if k.split(".")[0] in prefixes and k[-1] != "."}
    used |= set(re.findall(r'\bt\("(\w+)"', js)) | set(re.findall(r'data-i18n[\w-]*="([^"]+)"', page))
    used |= set(re.findall(r'"((?:error|run)\.\w+)"', server))
    used |= {f"clip.{k}" for k in ANIMATIONS} | {f"melody.{k}" for k in MELODIES} | {f"fx.{k}" for k in EFFECTS}
    used |= {f"color.{k}" for k in re.findall(r'"#[0-9a-f]{6}": "(\w+)"', js)}
    assert not used - set(en)
    dynamic = {"cat", "design", "weather", "screen", "run"}
    assert not {k for k in set(en) - used if k.split(".")[0] not in dynamic}


def test_page_defaults_match_the_english_texts():
    en, page = texts("en"), (ROOT / "static/index.html").read_text()
    for attr in ("title", "placeholder", "aria-label"):
        for text, key in re.findall(rf' {attr}="([^"]*)" data-i18n-{attr}="([^"]+)"', page):
            assert text == en[key]


@pytest.mark.parametrize(
    "header,lang,want",
    [("", None, "Done!"), ("de-DE,de;q=0.9", None, "Fertig!"), ("de", "en", "Done!"), ("", "de", "Fertig!")],
)
def test_language_on_the_clock(env, header, lang, want):
    c, fake, app = env
    c.post("/api/timer", json={"seconds": 60, "lang": lang}, headers={"Accept-Language": header})
    c.portal.call(app.state.timer.finished)
    assert fake.last("/api/notify")["text"] == want


def test_read_only_data_folder_is_reported(tmp_path, caplog):
    tmp_path.chmod(0o500)
    app = create_app(Clock("http://clock", httpx.MockTransport(FakeClock())), tmp_path, watch=False)
    assert "not writable" in caplog.text
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.post("/api/drawings", json={"pixels": [1] * 256})
        assert r.status_code == 500 and r.json() == {"detail": "error.storage"}
    tmp_path.chmod(0o700)
