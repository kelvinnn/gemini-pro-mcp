"""A local record of what was sent where: one JSON object per line.

Each entry holds the time, the tool, the destination service, the local paths
involved and character or byte counts. It never holds file contents, prompts or
answers. The file is `audit.jsonl` in the config folder (GEMINI_PRO_CONFIG_DIR,
default ~/.config/gemini-pro-mcp), readable only by the user (mode 600).
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import config_dir


def log_path() -> Path:
    return config_dir() / "audit.jsonl"


def file_entry(path: str | Path, chars: int | None = None) -> dict[str, Any]:
    """A file as logged: its path and size, plus how many characters were sent."""
    path = Path(path)
    entry: dict[str, Any] = {"path": str(path)}
    try:
        entry["bytes"] = path.stat().st_size
    except OSError:
        pass
    if chars is not None:
        entry["chars"] = chars
    return entry


def record(
    tool: str,
    destination: str,
    *,
    files: list[dict[str, Any] | str | Path] | None = None,
    prompt_chars: int | None = None,
    **extra: Any,
) -> None:
    """Appends one entry. Never raises: a full disk must not break a tool call."""
    entry: dict[str, Any] = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool": tool,
        "destination": destination,
    }
    if files:
        entry["files"] = [f if isinstance(f, dict) else file_entry(f) for f in files]
    if prompt_chars is not None:
        entry["prompt_chars"] = prompt_chars
    entry.update({k: v for k, v in extra.items() if v is not None})
    path = log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if os.name != "nt":
            os.chmod(path, 0o600)
    except OSError as e:
        print(f"gemini-pro-mcp: could not write the audit log {path}: {e}", file=sys.stderr)
