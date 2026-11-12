"""One server-side Chromium session for capturing platform login cookies.

The admin UI shows screenshots (usually a QR code). Cookies never leave this
process except encrypted into settings and config.ini.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import time
from dataclasses import dataclass
from urllib.parse import urlparse

logger = logging.getLogger("live_admin.cookie_browser")

_SESSION_SECONDS = 600
_VIEWPORT = {"width": 1280, "height": 800}
_LAUNCH_ARGS = (
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-blink-features=AutomationControlled",
)


def kuaishou_profile_dir() -> str:
    """Persistent Chromium profile for QR login only (not shared with recorder)."""
    path = "/recorder/config/kuaishou-login-profile"
    os.makedirs(path, exist_ok=True)
    return path


@dataclass(frozen=True)
class PlatformLogin:
    key: str
    label: str
    setting_key: str
    start_url: str
    domains: tuple[str, ...]
    click_texts: tuple[str, ...]


PLATFORMS: dict[str, PlatformLogin] = {
    "kuaishou": PlatformLogin(
        key="kuaishou",
        label="快手",
        setting_key="kuaishou_cookie",
        start_url="https://live.kuaishou.com/",
        domains=("kuaishou.com", "gifshow.com"),
        click_texts=("登录", "立即登录"),
    ),
    "douyin": PlatformLogin(
        key="douyin",
        label="抖音",
        setting_key="douyin_cookie",
        start_url="https://live.douyin.com/",
        domains=("douyin.com", "douyin.cn", "iesdouyin.com"),
        click_texts=("登录",),
    ),
}


def cookie_header(cookies: list[dict], domains: tuple[str, ...]) -> str:
    chosen: dict[str, str] = {}
    for item in cookies:
        domain = str(item.get("domain") or "").lstrip(".").lower()
        if domains and not any(domain == suffix or domain.endswith("." + suffix) for suffix in domains):
            continue
        name = str(item.get("name") or "").strip()
        value = item.get("value")
        if not name or value is None:
            continue
        chosen[name] = str(value)
    return "; ".join(f"{name}={value}" for name, value in chosen.items())


def _cookie_value(header: str, name: str) -> str:
    prefix = name.lower() + "="
    for part in header.split(";"):
        piece = part.strip()
        if piece.lower().startswith(prefix):
            return piece.split("=", 1)[1].strip()
    return ""


def douyin_cookie_looks_logged_in(cookie: str) -> bool:
    for name in ("sessionid", "sessionid_ss", "sid_guard", "uid_tt"):
        if _cookie_value(cookie, name):
            return True
    return False


def kuaishou_browser_login_ready(cookie: str) -> bool:
    """Guest cookies may include passToken/kwssectoken; require an account session marker."""
    for name in ("userId", "bUserId", "kuaishou.server.web_st", "kuaishou.server.web_ph"):
        if _cookie_value(cookie, name):
            return True
    return False


def allowed_room_url(platform: str, url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        raise ValueError("直播间地址需要是 https 链接")
    suffixes = ("kuaishou.com",) if platform == "kuaishou" else ("douyin.com",)
    if not any(host == suffix or host.endswith("." + suffix) for suffix in suffixes):
        raise ValueError("只能打开当前平台的直播间")
    return url


def _playwright_cookies(header: str, domain: str) -> list[dict]:
    items: list[dict] = []
    for part in (header or "").split(";"):
        piece = part.strip()
        if "=" not in piece:
            continue
        name, value = piece.split("=", 1)
        name = name.strip()
        if not name:
            continue
        items.append({"name": name, "value": value.strip(), "domain": domain, "path": "/"})
    return items


async def _slider_point(page) -> tuple[float, float] | None:
    frames = [page.main_frame, *[frame for frame in page.frames if frame != page.main_frame]]
    for frame in frames:
        try:
            point = await frame.evaluate(
                """() => {
                  const bar = document.querySelector(".bar-container, [class*='bar-container']");
                  if (!bar) return null;
                  const b = bar.getBoundingClientRect();
                  if (b.width < 40 || b.height < 10) return null;
                  return {x: b.x + 28, y: b.y + b.height / 2};
                }"""
            )
        except Exception:
            continue
        if not point:
            continue
        if frame == page.main_frame:
            return float(point["x"]), float(point["y"])
        try:
            host = await frame.frame_element()
            box = await host.bounding_box()
        except Exception:
            continue
        if box:
            return float(box["x"] + point["x"]), float(box["y"] + point["y"])
    return None


def login_ready(platform: str, cookie: str) -> bool:
    if platform == "kuaishou":
        return kuaishou_browser_login_ready(cookie)
    if platform == "douyin":
        return douyin_cookie_looks_logged_in(cookie)
    return False


_OPEN_TIMEOUT_SECONDS = 120


class CookieBrowser:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._io = asyncio.Lock()
        self._generation = 0
        self._open_task: asyncio.Task | None = None
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._shot: str | None = None
        self.platform: str | None = None
        self.phase = "idle"
        self.message = "尚未打开浏览器"
        self.cookie_header = ""
        self.error = ""
        self._touched = 0.0
        self._slider_held = False
        self._slider_pos: tuple[float, float] | None = None

    def _touch(self) -> None:
        self._touched = time.monotonic()

    def _expired(self) -> bool:
        return bool(self._touched) and time.monotonic() - self._touched > _SESSION_SECONDS

    async def start(self, platform: str, url: str = "", cookie_header: str = "") -> dict:
        spec = PLATFORMS.get(platform)
        if spec is None:
            raise ValueError("仅支持快手、抖音")
        room_url = allowed_room_url(platform, url)
        async with self._lock:
            self._generation += 1
            generation = self._generation
            await self._cancel_open_task_unlocked()
            self.platform = platform
            self.phase = "opening"
            self.message = "正在打开直播间" if room_url else f"正在打开{spec.label}登录页"
            self.cookie_header = ""
            self._shot = None
            self.error = ""
            self._slider_held = False
            self._slider_pos = None
            self._touch()
        self._open_task = asyncio.create_task(self._open(spec, generation, room_url, cookie_header))
        return await self.status(include_screenshot=False)

    async def open_room(self, platform: str, url: str, cookie_header: str = "") -> dict:
        spec = PLATFORMS.get(platform)
        if spec is None:
            raise ValueError("仅支持快手、抖音")
        room_url = allowed_room_url(platform, url)
        if not room_url:
            raise ValueError("请填写直播间地址")
        async with self._lock:
            page = self._page if self.platform == platform else None
            if page is None:
                page = None
            else:
                self.phase = "opening"
                self.message = "正在打开直播间"
                self._touch()
                generation = self._generation
        if page is None:
            return await self.start(platform, room_url, cookie_header)
        asyncio.create_task(self._goto(page, room_url, generation))
        return await self.status(include_screenshot=False)

    async def _goto(self, page, room_url: str, generation: int) -> None:
        async with self._io:
            try:
                await page.goto(room_url, wait_until="domcontentloaded", timeout=45000)
                await page.wait_for_timeout(1200)
                async with self._lock:
                    if generation != self._generation or self._page is None:
                        return
                    self.phase = "waiting"
                    self.message = "若出现滑块，点「按住」，再用「右移」对齐缺口，然后点「松开」。"
                    self._touch()
                    await self._refresh_unlocked()
            except Exception:
                logger.exception("cookie browser failed to open room")
                async with self._lock:
                    if generation != self._generation:
                        return
                    self.phase = "error"
                    self.message = "打开直播间失败"

    async def _open(self, spec: PlatformLogin, generation: int, room_url: str = "", cookie_header: str = "") -> None:
        try:
            await asyncio.wait_for(
                self._open_unlocked(spec, generation, room_url, cookie_header),
                timeout=_OPEN_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            logger.error("cookie browser open timed out platform=%s", spec.key)
            async with self._lock:
                if generation == self._generation:
                    self.phase = "error"
                    self.error = "打开登录页超时"
                    self.message = "打开登录页超时，请点「关闭浏览器」后重试。"
                    await self._close_unlocked()
        except asyncio.CancelledError:
            async with self._lock:
                await self._close_unlocked()
            raise
        finally:
            async with self._lock:
                task = self._open_task
                if task is not None and task.done():
                    self._open_task = None

    async def _open_unlocked(
        self, spec: PlatformLogin, generation: int, room_url: str = "", cookie_header: str = ""
    ) -> None:
        playwright = browser = context = page = None
        async with self._io:
            try:
                try:
                    from playwright.async_api import async_playwright
                except ImportError as exc:
                    raise RuntimeError("服务器未安装 Playwright，无法打开 Chromium") from exc
                playwright = await async_playwright().start()
                if spec.key == "kuaishou":
                    context = await playwright.chromium.launch_persistent_context(
                        kuaishou_profile_dir(),
                        headless=True,
                        locale="zh-CN",
                        viewport=_VIEWPORT,
                        args=_LAUNCH_ARGS,
                    )
                    browser = context
                    page = context.pages[0] if context.pages else await context.new_page()
                else:
                    browser = await playwright.chromium.launch(headless=True, args=_LAUNCH_ARGS)
                    context = await browser.new_context(locale="zh-CN", viewport=_VIEWPORT)
                    page = await context.new_page()
                await context.add_init_script(
                    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
                )
                if cookie_header.strip() and login_ready(spec.key, cookie_header):
                    seeded = _playwright_cookies(cookie_header, "." + spec.domains[0])
                    if seeded:
                        await context.add_cookies(seeded)
                await page.goto(room_url or spec.start_url, wait_until="domcontentloaded", timeout=45000)
                await page.wait_for_timeout(1200)
                if not room_url:
                    await self._click_texts(page, spec.click_texts)
                async with self._lock:
                    if generation != self._generation:
                        await _close_browser(playwright, browser)
                        return
                    self._playwright = playwright
                    self._browser = browser
                    self._context = context
                    self._page = page
                    self.phase = "waiting"
                    if room_url:
                        self.message = "若出现滑块，点「按住」，再用「右移」对齐缺口，然后点「松开」。通过后保存并关闭浏览器。"
                    else:
                        self.message = f"请用{spec.label} App 扫码登录。扫码后点「保存并同步」。"
                    self._touch()
                    await self._refresh_unlocked()
            except Exception as exc:
                logger.exception("cookie browser failed to open %s", spec.key)
                await _close_browser(playwright, browser)
                async with self._lock:
                    if generation != self._generation:
                        return
                    self.phase = "error"
                    self.error = "打开登录页失败"
                    busy = "Singleton" in str(exc) or "profile" in str(exc).lower()
                    self.message = "录制进程正在查看快手，请过几秒再打开。" if busy else f"打开{spec.label}登录页失败：{type(exc).__name__}"

    async def click(self, text: str) -> dict:
        text = text.strip()[:20]
        if not text:
            raise ValueError("请填写要点击的文字")
        async with self._lock:
            self._ensure_page()
            page = self._page
            self._touch()
        async with self._io:
            await self._click_texts(page, (text,))
            async with self._lock:
                if self._page is not None:
                    self._track_page_unlocked()
                    self.message = f"已尝试点击「{text}」"
                    await self._refresh_unlocked()
                    self._touch()
        return await self.status(include_screenshot=True)

    async def drag(self, x1: float, y1: float, x2: float, y2: float) -> dict:
        box = _VIEWPORT
        def clamp(value: float, limit: int) -> float:
            return min(max(float(value), 0), limit)

        start_x = clamp(x1, box["width"])
        start_y = clamp(y1, box["height"])
        end_x = clamp(x2, box["width"])
        end_y = clamp(y2, box["height"])
        async with self._lock:
            self._ensure_page()
            page = self._page
            self._touch()
        async with self._io:
            await page.mouse.move(start_x, start_y)
            await page.mouse.down()
            steps = 24
            for step in range(1, steps + 1):
                await page.mouse.move(
                    start_x + (end_x - start_x) * step / steps,
                    start_y + (end_y - start_y) * step / steps,
                )
                await page.wait_for_timeout(20)
            await page.mouse.up()
            await page.wait_for_timeout(900)
            async with self._lock:
                if self._page is not None:
                    self.message = "已拖动滑块。验证通过后点「保存并同步」。"
                    await self._refresh_unlocked()
                    self._touch()
        return await self.status(include_screenshot=True)

    async def slider(self, action: str, dx: float = 0) -> dict:
        action = action.strip().lower()
        if action not in {"hold", "move", "release"}:
            raise ValueError("操作无效")
        dx = max(-220.0, min(220.0, float(dx or 0)))
        async with self._lock:
            self._ensure_page()
            page = self._page
            self._touch()
        async with self._io:
            if action == "release":
                await page.mouse.up()
                self._slider_held = False
                message = "已松开。验证通过后点保存并同步，再关闭浏览器。没对齐就再点按住。"
            else:
                if not self._slider_held or self._slider_pos is None:
                    pos = await _slider_point(page)
                    if pos is None:
                        raise RuntimeError("画面上还没有滑块，请先打开直播间")
                    await page.mouse.move(pos[0], pos[1])
                    await page.mouse.down()
                    self._slider_held = True
                    self._slider_pos = pos
                if action == "move" and dx:
                    x, y = self._slider_pos
                    x = min(max(x + dx, 0), _VIEWPORT["width"])
                    await page.mouse.move(x, y, steps=12)
                    self._slider_pos = (x, y)
                message = "已按住滑块。点右移，缺口对齐后点松开。" if action == "hold" else "已移动滑块。对齐后点松开。"
            await page.wait_for_timeout(250)
            async with self._lock:
                if self._page is not None:
                    self.message = message
                    await self._refresh_unlocked()
                    self._touch()
        return await self.status(include_screenshot=True)

    async def reload(self) -> dict:
        async with self._lock:
            self._ensure_page()
            page = self._page
            self._touch()
        async with self._io:
            await page.reload(wait_until="domcontentloaded", timeout=45000)
            async with self._lock:
                self._track_page_unlocked()
                page = self._page
                spec = PLATFORMS.get(self.platform or "")
            if spec and page is not None:
                await self._click_texts(page, spec.click_texts)
            async with self._lock:
                self.message = "已刷新登录页"
                await self._refresh_unlocked()
        return await self.status(include_screenshot=True)

    async def status(self, *, include_screenshot: bool = True) -> dict:
        async with self._lock:
            if self._page and self._expired():
                await self._close_unlocked()
                self._shot = None
                self.message = "登录窗口已超时关闭"
            page = self._page
            phase = self.phase
        if include_screenshot and page is not None and phase != "opening" and not self._io.locked():
            try:
                async with self._io:
                    async with self._lock:
                        if self._page is None:
                            page = None
                        else:
                            self._track_page_unlocked()
                            page = self._page
                    if page is not None:
                        raw = await page.screenshot(type="jpeg", quality=55, timeout=8000)
                        shot = base64.b64encode(raw).decode("ascii")
                        async with self._lock:
                            if self._page is not None:
                                self._shot = shot
                                await self._refresh_unlocked()
            except Exception:
                logger.exception("cookie browser screenshot failed")
        async with self._lock:
            spec = PLATFORMS.get(self.platform or "")
            active = self._page is not None or self.phase == "opening"
            return {
                "active": active,
                "platform": self.platform,
                "label": spec.label if spec else "",
                "phase": self.phase,
                "message": self.message,
                "login_ready": login_ready(self.platform or "", self.cookie_header),
                "cookie_length": len(self.cookie_header),
                "screenshot": self._shot if include_screenshot else None,
            }

    async def captured_cookie(self) -> tuple[str, str, bool]:
        async with self._io:
            async with self._lock:
                self._ensure_page()
                self._track_page_unlocked()
                await self._refresh_unlocked()
                spec = PLATFORMS[self.platform or ""]
                ready = login_ready(spec.key, self.cookie_header)
                if not ready:
                    raise RuntimeError("尚未检测到登录，请先用手机扫码")
                return spec.setting_key, self.cookie_header, True

    async def stop(self) -> dict:
        page = None
        async with self._lock:
            page = self._page if self._slider_held else None
        if page is not None:
            try:
                await page.mouse.up()
            except Exception:
                pass
        async with self._lock:
            self._generation += 1
            await self._cancel_open_task_unlocked()
            self.phase = "idle"
            self.message = "浏览器已关闭"
            self.platform = None
            self.cookie_header = ""
            self._shot = None
            self._slider_held = False
            self._slider_pos = None
        return await self.status(include_screenshot=False)

    def _ensure_page(self) -> None:
        if self._page is None:
            raise RuntimeError("浏览器未打开")

    def _track_page_unlocked(self) -> None:
        if self._context is None:
            return
        try:
            pages = [page for page in self._context.pages if not page.is_closed()]
        except Exception:
            return
        if pages:
            self._page = pages[-1]

    async def _refresh_unlocked(self) -> None:
        if self._context is None or not self.platform:
            return
        spec = PLATFORMS[self.platform]
        try:
            cookies = await self._context.cookies()
        except Exception:
            logger.exception("cookie browser could not read cookies")
            return
        self.cookie_header = cookie_header(cookies, spec.domains)
        if login_ready(spec.key, self.cookie_header):
            self.phase = "logged_in"
            self.message = f"已检测到{spec.label}登录，请保存并同步。保存后需重启录制进程。"

    async def _click_texts(self, page, texts: tuple[str, ...]) -> None:
        for text in texts:
            try:
                button = page.locator("button, a, [role='button']").filter(has_text=text).first
                if await button.is_visible(timeout=1500):
                    await button.click(timeout=3000)
                    await page.wait_for_timeout(800)
                    return
            except Exception:
                pass
            try:
                locator = page.get_by_text(text, exact=True).first
                if await locator.is_visible(timeout=1000):
                    await locator.click(timeout=3000)
                    await page.wait_for_timeout(800)
                    return
            except Exception:
                continue

    async def _cancel_open_task_unlocked(self) -> None:
        task = self._open_task
        self._open_task = None
        if task and not task.done():
            task.cancel()
        await self._close_unlocked()
        if task and not task.done():
            try:
                await asyncio.wait_for(task, timeout=8)
            except (asyncio.CancelledError, asyncio.TimeoutError):
                pass

    async def _close_unlocked(self) -> None:
        playwright, browser = self._playwright, self._browser
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        await _close_browser(playwright, browser)


async def _close_browser(playwright, browser) -> None:
    try:
        if browser is not None:
            await browser.close()
    except Exception:
        logger.debug("browser close failed", exc_info=True)
    try:
        if playwright is not None:
            await playwright.stop()
    except Exception:
        logger.debug("playwright stop failed", exc_info=True)


browser = CookieBrowser()
