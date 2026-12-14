"""Per-call and per-day spending caps, kept in a local ledger file.

Two kinds of spending are tracked separately:

- Flow credits (the Flow tools): the cost Flow states in its permission
  question, or an estimate when it cannot be read;
- US dollars for the paid Gemini API media tools: an estimate from the model,
  length and size, made before the call.

Caps come from Settings (environment variables):

  GEMINI_PRO_FLOW_MAX_CREDITS_PER_CALL   default 100
  GEMINI_PRO_FLOW_MAX_CREDITS_PER_DAY    default 300
  GEMINI_PRO_MEDIA_MAX_USD_PER_CALL      default 2
  GEMINI_PRO_MEDIA_MAX_USD_PER_DAY       default 10

A call that would go over a cap is refused before anything is spent. The ledger
is `spending.json` in the config folder (mode 600), one total per local day; it
is shared by every server process on the machine. Each charge is also written to
the audit log.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from . import audit
from .config import Settings, config_dir

FLOW = "flow_credits"
MEDIA = "media_usd"

_LIMITS = {
    FLOW: (
        "flow_max_credits_per_call",
        "flow_max_credits_per_day",
        "GEMINI_PRO_FLOW_MAX_CREDITS_PER_CALL",
        "GEMINI_PRO_FLOW_MAX_CREDITS_PER_DAY",
        "Flow credits",
        "Google Flow",
    ),
    MEDIA: (
        "media_max_usd_per_call",
        "media_max_usd_per_day",
        "GEMINI_PRO_MEDIA_MAX_USD_PER_CALL",
        "GEMINI_PRO_MEDIA_MAX_USD_PER_DAY",
        "US dollars (estimated)",
        "Gemini API (Google Cloud billing)",
    ),
}


class SpendingRefused(RuntimeError):
    """A paid action was refused because it would go over a spending cap."""


def ledger_path() -> Path:
    return config_dir() / "spending.json"


@contextmanager
def _locked() -> Iterator[None]:
    """Serialises ledger updates across server processes (best effort on Windows)."""
    path = ledger_path().with_suffix(".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX)
        except ImportError:  # Windows
            pass
        yield
    finally:
        os.close(fd)


def _load() -> dict:
    try:
        data = json.loads(ledger_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict) -> None:
    path = ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
    os.replace(tmp, path)
    if os.name != "nt":
        os.chmod(path, 0o600)


def _today() -> str:
    return date.today().isoformat()


def spent_today(kind: str) -> float:
    return float(_load().get(_today(), {}).get(kind, 0))


def _fmt(amount: float) -> str:
    return f"{amount:g}" if float(amount).is_integer() else f"{amount:.2f}"


def _check(settings: Settings, kind: str, amount: float, tool: str, today: float) -> None:
    call_attr, day_attr, call_env, day_env, unit, _ = _LIMITS[kind]
    per_call, per_day = getattr(settings, call_attr), getattr(settings, day_attr)
    if amount > per_call:
        raise SpendingRefused(
            f"{tool} would spend about {_fmt(amount)} {unit}, more than the per-call cap of "
            f"{_fmt(per_call)} ({call_env}). Nothing was spent. Ask the user whether to "
            "raise the cap or make something smaller."
        )
    if today + amount > per_day:
        raise SpendingRefused(
            f"{tool} would spend about {_fmt(amount)} {unit}; {_fmt(today)} were already "
            f"spent today and the daily cap is {_fmt(per_day)} ({day_env}). Nothing was "
            "spent. Ask the user whether to raise the cap or wait until tomorrow."
        )


def check(settings: Settings, kind: str, amount: float, *, tool: str) -> None:
    """Raises SpendingRefused if `amount` would go over a cap. Records nothing."""
    _check(settings, kind, amount, tool, spent_today(kind))


def record(kind: str, amount: float, *, tool: str, estimated: bool = False) -> None:
    """Adds `amount` to today's total and to the audit log, without checking caps
    (for a payment that already happened)."""
    with _locked():
        _add(kind, amount, tool, estimated)


def charge(
    settings: Settings, kind: str, amount: float, *, tool: str, estimated: bool = False
) -> None:
    """Checks the caps and records the spending in one step, before paying."""
    with _locked():
        _check(settings, kind, amount, tool, float(_load().get(_today(), {}).get(kind, 0)))
        _add(kind, amount, tool, estimated)


def _add(kind: str, amount: float, tool: str, estimated: bool) -> None:
    data = _load()
    day = data.setdefault(_today(), {})
    day[kind] = round(float(day.get(kind, 0)) + amount, 4)
    _save(data)
    audit.record(
        tool,
        _LIMITS[kind][5],
        spent={kind: amount, "estimated": estimated},
        spent_today={kind: day[kind]},
    )


# -- Flow ----------------------------------------------------------------------

# Used when Flow's question does not state a price we can read: the highest price
# seen for one generation (an 8 second clip).
FLOW_FALLBACK_CREDITS = 12

_COST = re.compile(r"cost(?:ing|s)?\D{0,40}?(\d[\d,]*)\s*credits?", re.IGNORECASE)
_ANY = re.compile(r"(\d[\d,]*)\s*credits?", re.IGNORECASE)


def parse_flow_credits(text: str) -> int | None:
    """The credits a Flow permission question asks for, e.g. "...costing 12 credits?".
    Without a "cost" phrase, the largest credit figure in the text (erring high)."""
    match = _COST.search(text or "")
    if match:
        return int(match.group(1).replace(",", ""))
    figures = [int(m.replace(",", "")) for m in _ANY.findall(text or "")]
    return max(figures) if figures else None


# -- Gemini API media (estimates in US dollars) ----------------------------------

# Estimates from Google's published prices, kept on the high side.
VIDEO_USD_PER_SECOND = {"360p": 0.10, "720p": 0.10, "1080p": 0.15, "4k": 0.30}
VIDEO_SECONDS = 8  # one video_generate clip
EXTEND_SECONDS = 10  # the most video_edit adds
IMAGE_USD = {
    "gemini-nano-banana-2.1": {"1K": 0.034, "2K": 0.05, "4K": 0.11},
    "gemini-3.1-flash-lite-image": {"1K": 0.034, "2K": 0.034, "4K": 0.034},
    "gemini-3-pro-image": {"1K": 0.14, "2K": 0.14, "4K": 0.24},
}


def video_usd(resolution: str, seconds: int = VIDEO_SECONDS) -> float:
    rate = VIDEO_USD_PER_SECOND.get(resolution, max(VIDEO_USD_PER_SECOND.values()))
    return round(rate * seconds, 4)


def image_usd(model: str, size: str) -> float:
    prices = IMAGE_USD.get(model, IMAGE_USD["gemini-3-pro-image"])
    return prices.get(size, max(prices.values()))
