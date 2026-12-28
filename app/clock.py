"""Access to the clock. One request at a time, the ESP32 runs a simple web server.

The texts of ClockError are keys in static/i18n."""

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable

import httpx
from zeroconf import IPVersion, ServiceStateChange
from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

log = logging.getLogger("pixeluhr")
SERVICE = "_awtrix._tcp.local."


class ClockError(Exception):
    pass


class ClockLocked(ClockError):
    pass


async def scan(report: Callable[[str, str], None], seconds: float = 8) -> None:
    """For a few seconds, reports every AWTRIX 3 clock on the home network (mDNS) as (id, address)."""
    names: asyncio.Queue[str] = asyncio.Queue()

    def changed(zeroconf, service_type, name, state_change) -> None:
        if state_change is not ServiceStateChange.Removed:
            names.put_nowait(name)

    async with AsyncZeroconf(ip_version=IPVersion.V4Only) as zc:
        browser = AsyncServiceBrowser(zc.zeroconf, SERVICE, handlers=[changed])
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(seconds):
                while True:
                    info = AsyncServiceInfo(SERVICE, await names.get())
                    if not await info.async_request(zc.zeroconf, 3000) or not info.parsed_addresses():
                        names.put_nowait(info.name)  # the answer got lost, normal on Wi-Fi
                    elif info.properties.get(b"type") == b"awtrix3":
                        report(info.name.split(".")[0], f"http://{info.parsed_addresses()[0]}:{info.port}")
        await browser.async_cancel()


class Clock:
    """Fixed if `url` is given. Otherwise the remembered clock `known` (id, address) is used, and `seek` searches in
    the background while it is missing. Without a remembered clock the first one found wins; `on_bound` is told."""

    def __init__(
        self,
        url: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
        auth=("", ""),
        known: tuple[str, str] = ("", ""),
        on_bound: Callable[[str, str], None] = lambda *_: None,
        scan: Callable = scan,
    ):
        self.fixed = bool(url)
        self.id, address = ("", url) if url else known
        self.http = httpx.AsyncClient(base_url=address, timeout=httpx.Timeout(8, connect=4), transport=transport)
        self.set_auth(*auth)
        self.on_bound, self.scan = on_bound, scan
        self.found: dict[str, str] = {}
        self.wanted = asyncio.Event()
        if not address:
            self.wanted.set()
        self.lock = asyncio.Lock()
        self.icons: dict[str, bytes] = {}  # last uploads; never write the same data to flash twice
        self._screen: tuple[float, list[int]] = (0.0, [])

    @property
    def address(self) -> str:
        return str(self.http.base_url).rstrip("/") if self.http.base_url.host else ""

    def set_auth(self, user: str, password: str) -> None:
        self.http.auth = (user, password) if user else None

    def bind(self, clock_id: str, url: str) -> None:
        if (clock_id, url) != (self.id, self.address):
            log.info("Clock %s: %s", clock_id, url)
            if clock_id != self.id:
                self.icons.clear()
            self.id, self.http.base_url = clock_id, url
            self.on_bound(clock_id, url)

    def _report(self, clock_id: str, url: str) -> None:
        self.found[clock_id] = url
        if not self.fixed and self.id in ("", clock_id):
            self.bind(clock_id, url)

    async def seek(self) -> None:
        """Runs in the background and only searches if the clock is missing or someone wants to see the list."""
        misses = 0
        while True:
            await self.wanted.wait()
            seen: list[str] = []

            def report(clock_id: str, url: str, seen=seen) -> None:
                seen.append(clock_id)
                self._report(clock_id, url)

            try:
                await self.scan(report)
            except OSError as e:
                log.warning("Search failed: %s", e)
            if self.fixed or self.id in seen:
                misses = 0
                self.wanted.clear()
            else:
                misses += 1
                await asyncio.sleep(min(60, 2 * misses - 1))

    async def _req(self, method: str, path: str, **kw) -> httpx.Response:
        if not self.address:
            self.wanted.set()
            raise ClockError("error.searching")
        async with self.lock:
            try:
                r = await self.http.request(method, path, **kw)
            except httpx.HTTPError as e:
                if not self.fixed and isinstance(e, httpx.ConnectError | httpx.ConnectTimeout):
                    self.wanted.set()  # it may have a new address
                raise ClockError("error.offline") from e
        if r.status_code == 401:
            raise ClockLocked("error.clock_locked")
        if r.status_code >= 400:
            log.warning("The clock answered %s with status %d", path, r.status_code)
            raise ClockError("error.clock_failed")
        return r

    async def get(self, path: str):
        return (await self._req("GET", path)).json()

    async def post(self, path: str, json=None, content: str | None = None, **params) -> None:
        kw = {"params": params} if params else {}
        if json is not None:
            kw["json"] = json
        elif content is not None:
            kw["content"] = content
        await self._req("POST", path, **kw)

    async def screen(self) -> list[int]:
        if time.monotonic() - self._screen[0] > 0.6:
            self._screen = (time.monotonic(), await self.get("/api/screen"))
        return self._screen[1]

    async def upload_icon(self, name: str, data: bytes) -> None:
        if self.icons.get(name) == data:
            return
        self.icons.pop(name, None)
        await self._req("POST", "/edit", files={"data": (f"/ICONS/{name}.gif", data, "image/gif")})
        self.icons[name] = data

    async def delete_icon(self, name: str) -> None:
        self.icons.pop(name, None)
        await self._req("DELETE", "/edit", params={"path": f"/ICONS/{name}.gif"})
