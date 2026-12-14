"""A dedicated Chrome profile for the browser tools, driven by Playwright over a pipe.

The user signs in to Google themselves in this profile (`gemini-pro-mcp
flow-login`), which opens plain Chrome with no automation and no debugging port;
the server never sees or types credentials. The tools then start the same
profile with Playwright's `launch_persistent_context`: Playwright talks to Chrome
over a pipe (--remote-debugging-pipe), so no TCP debugging port is opened and no
other local program can attach to the signed-in browser while it runs. There
are no stealth tricks: if Google asks for a CAPTCHA or another check, the user
answers it in that window.

Safeguards:
- the profile folder is created with mode 700;
- the browser closes after GEMINI_PRO_BROWSER_IDLE_SECONDS (default 600)
  without a browser tool call;
- every request goes through sites.py: account, payment and subscription pages
  never load, and tabs only navigate to the Google AI sites the tools use.
"""

from __future__ import annotations

import asyncio
import os
import platform
import shutil
import subprocess
import time
from pathlib import Path

from .. import sites
from ..config import Settings

FLOW_URL = "https://flow.google.com/"

# Playwright starts Chrome with a mock keychain and a plain-text password store.
# flow-login signs in with normal Chrome, which encrypts cookies with the real
# keychain (macOS Keychain, or the desktop keyring on Linux), so with Playwright's
# defaults the automated Chrome could not read them and would look signed out.
KEEP_REAL_KEYCHAIN = ["--use-mock-keychain", "--password-store=basic"]

CHROME_ARGS = [
    "--no-first-run",
    "--no-default-browser-check",
    # Flow's labels follow the browser language; the tools expect English.
    "--lang=en-US",
    "--accept-lang=en-US,en",
    # Several Google apps run in tabs at once (Flow, Gemini, Notebook...);
    # Chrome would otherwise pause the background ones mid-answer.
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
]


class FlowError(RuntimeError):
    pass


_locks: dict[str, asyncio.Lock] = {}


def lock_for(host: str) -> asyncio.Lock:
    """One driver per site tab at a time; different sites run side by side."""
    if host not in _locks:
        _locks[host] = asyncio.Lock()
    return _locks[host]


def find_chrome() -> str | None:
    custom = os.environ.get("GEMINI_PRO_CHROME")
    if custom:  # a path, or a program name on PATH; None if it is neither
        return shutil.which(custom)
    system = platform.system()
    candidates: list[Path | str | None] = []
    if system == "Windows":
        for base in (
            os.environ.get("PROGRAMFILES"),
            os.environ.get("PROGRAMFILES(X86)"),
            os.environ.get("LOCALAPPDATA"),
        ):
            if base:
                candidates.append(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")
    elif system == "Darwin":
        candidates.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        candidates.append(shutil.which(name))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(candidate)
    return None


def chrome_missing() -> str:
    """Why find_chrome() found nothing, and what to do."""
    custom = os.environ.get("GEMINI_PRO_CHROME")
    if custom:
        return f"GEMINI_PRO_CHROME is set to '{custom}', which is not a program; fix or unset it"
    return "install Google Chrome or set GEMINI_PRO_CHROME to its path"


def secure_profile(folder: Path) -> Path:
    """Creates the profile folder if needed and makes it private to the user."""
    folder.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        os.chmod(folder, 0o700)
    return folder


def login(settings: Settings) -> int:
    """CLI: opens the profile in plain Chrome (no automation, no debugging port)
    so the user can sign in to Google."""
    chrome = find_chrome()
    if not chrome:
        print(f"Error: Google Chrome was not found: {chrome_missing()}.")
        return 1
    profile = secure_profile(settings.flow_profile_dir)
    flags = 0
    if platform.system() == "Windows":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [chrome, f"--user-data-dir={profile}", *CHROME_ARGS, FLOW_URL],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        start_new_session=platform.system() != "Windows",
    )
    print(
        "A Chrome window with the browser-tools profile is open at flow.google.com.\n"
        "1. Sign in with the Google account that has Google AI Pro / Ultra\n"
        "   (consider a separate Google account for automation).\n"
        "2. Open Flow once and accept its terms if asked.\n"
        "3. Quit that Chrome when done (on macOS: Chrome > Quit, or Cmd+Q; closing\n"
        "   the window is not enough). The MCP server starts the profile itself and\n"
        "   cannot while this Chrome is running.\n"
        f"Profile folder: {profile}"
    )
    return 0


async def guard_request(route) -> None:
    """Request route for the whole browser: see sites.py."""
    request = route.request
    reason = sites.blocked_reason(request.url)
    if reason is None and request.is_navigation_request():
        frame = request.frame
        if frame is not None and frame.parent_frame is None:  # a tab, not an iframe
            reason = sites.navigation_reason(request.url)
    if reason:
        await route.abort("blockedbyclient")
    else:
        await route.continue_()


def needs_guard(url: str) -> bool:
    """Requests to the AI sites themselves skip the route (it slows every request);
    anything else is checked."""
    host = sites.host_of(url)
    if not url.startswith(("http://", "https://")):
        return False
    return host not in sites.OPERATE or sites.blocked_reason(url) is not None


# One browser per server process, shared by every tool call.
_shared: dict = {
    "playwright": None,
    "context": None,
    "loop": None,
    "users": 0,
    "last_used": 0.0,
    "idle_task": None,
}

_connect_lock: asyncio.Lock | None = None
_connect_loop: asyncio.AbstractEventLoop | None = None


async def connect(settings: Settings):
    """Returns (playwright, context): the signed-in profile, started if needed.
    The context is shared and stays open; callers must call release() when done
    with it, and must not close it."""
    global _connect_lock, _connect_loop
    loop = asyncio.get_running_loop()
    if _connect_lock is None or _connect_loop is not loop:
        _connect_lock, _connect_loop = asyncio.Lock(), loop
    async with _connect_lock:
        result = await _connect(settings, loop)
        _shared["users"] += 1
        _shared["last_used"] = time.monotonic()
        return result


def release() -> None:
    """A tool call is done with the browser; the idle timer starts again."""
    _shared["users"] = max(0, _shared["users"] - 1)
    _shared["last_used"] = time.monotonic()


def _alive(context) -> bool:
    return context is not None and not getattr(context, "_gpm_closed", False)


async def _connect(settings: Settings, loop: asyncio.AbstractEventLoop):
    context = _shared["context"]
    if _alive(context) and _shared["loop"] is loop:
        return _shared["playwright"], context
    await _close_shared()
    try:
        from playwright.async_api import async_playwright
    except ImportError as e:
        raise FlowError(
            "The browser tools need Playwright: install the [flow] extra "
            "(`uv sync --locked --extra flow` in your checkout)."
        ) from e
    chrome = find_chrome()
    if not chrome:
        raise FlowError(f"Google Chrome was not found: {chrome_missing()}.")
    profile = secure_profile(settings.flow_profile_dir)
    playwright = await async_playwright().start()
    try:
        context = await playwright.chromium.launch_persistent_context(
            str(profile),
            executable_path=chrome,
            headless=False,
            args=CHROME_ARGS,
            ignore_default_args=KEEP_REAL_KEYCHAIN,
            accept_downloads=True,
            no_viewport=True,
        )
    except BaseException as e:
        await playwright.stop()
        if isinstance(e, Exception):
            raise FlowError(
                "Chrome could not start the browser-tools profile. Close any Chrome window "
                f"using {profile} (for example the flow-login window) and try again. "
                f"({type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''})"
            ) from e
        raise

    def on_close(*_args) -> None:
        context._gpm_closed = True

    context.on("close", on_close)
    await context.route(needs_guard, guard_request)
    _shared.update(playwright=playwright, context=context, loop=loop)
    if settings.browser_idle_seconds > 0:
        _shared["idle_task"] = loop.create_task(_close_when_idle(settings.browser_idle_seconds))
    return playwright, context


async def _close_shared() -> None:
    context, playwright = _shared["context"], _shared["playwright"]
    task = _shared["idle_task"]
    _shared.update(context=None, playwright=None, idle_task=None, users=0)
    if task is not None and task is not asyncio.current_task():
        task.cancel()
    for closer in (getattr(context, "close", None), getattr(playwright, "stop", None)):
        if closer is None:
            continue
        try:
            await closer()
        except Exception:
            pass


async def _close_when_idle(idle_seconds: float) -> None:
    """Closes the browser once no tool has used it for `idle_seconds`."""
    while True:
        await asyncio.sleep(min(30.0, idle_seconds))
        idle = time.monotonic() - _shared["last_used"]
        if _shared["users"] == 0 and idle >= idle_seconds:
            lock = _connect_lock or asyncio.Lock()
            async with lock:  # no tool call may pick the browser up meanwhile
                if _shared["users"] == 0:
                    await _close_shared()
                    return
