"""Checks on local files and folders before anything leaves the machine.

Every file whose content goes to a Google service (embedded in a Gemini prompt,
uploaded to the Gemini API, a Notebook, the Gemini app or any Google page) and
every folder handed to the Antigravity CLI passes through `check_file` or
`check_folder` first. They refuse:

- likely secrets, by name: `.env*`, `*.pem`, `*.key`, `id_rsa*`, `id_ed25519*`,
  `credentials*`, `*.p12`, `.npmrc`, `.pypirc`, `.netrc`;
- files and folders the repository's .gitignore ignores (`git check-ignore`),
  which is where most local-only configuration and keys live;
- anything outside GEMINI_PRO_ALLOWED_ROOTS, when that is set (symlinks are
  resolved first, so a link cannot point the check somewhere else).

The error always names the refused path, so the user can see what was held back.
"""

from __future__ import annotations

import fnmatch
import os
import shutil
import subprocess
from collections.abc import Iterable
from pathlib import Path

# Matched case-insensitively against the file or folder name.
SECRET_PATTERNS: tuple[str, ...] = (
    ".env*",
    "*.pem",
    "*.key",
    "id_rsa*",
    "id_ed25519*",
    "credentials*",
    "*.p12",
    ".npmrc",
    ".pypirc",
    ".netrc",
)


class OutboundRefused(ValueError):
    """A path was held back because it may hold secrets or is outside the allowed roots."""


def secret_pattern(name: str) -> str | None:
    """The pattern a file name matches, or None."""
    lowered = name.lower()
    for pattern in SECRET_PATTERNS:
        if fnmatch.fnmatchcase(lowered, pattern):
            return pattern
    return None


def allowed_roots() -> list[Path]:
    """GEMINI_PRO_ALLOWED_ROOTS as resolved folders (os.pathsep-separated); [] if unset."""
    raw = os.environ.get("GEMINI_PRO_ALLOWED_ROOTS", "")
    roots = []
    for part in raw.split(os.pathsep):
        part = part.strip()
        if part:
            roots.append(Path(part).expanduser().resolve())
    return roots


def _inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def check_root(path: Path) -> Path:
    """Resolves `path` (following symlinks) and refuses it outside the allowed roots."""
    resolved = Path(path).expanduser().resolve()
    roots = allowed_roots()
    if roots and not any(_inside(resolved, root) for root in roots):
        listed = os.pathsep.join(str(r) for r in roots)
        raise OutboundRefused(
            f"Refused {resolved}: it is outside GEMINI_PRO_ALLOWED_ROOTS ({listed})."
        )
    return resolved


def git_ignored(path: Path) -> bool:
    """Whether the git repository holding `path` ignores it. False outside a repo
    or when git is not installed."""
    git = shutil.which("git")
    if not git:
        return False
    folder = path if path.is_dir() else path.parent
    try:
        result = subprocess.run(
            [git, "-C", str(folder), "check-ignore", "-q", "--", str(path)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0  # 1: not ignored, 128: not a repository


def _check_name_and_ignore(resolved: Path, original: Path) -> None:
    # Check both the name given and the name the symlink points to.
    for name in {original.name, resolved.name}:
        pattern = secret_pattern(name)
        if pattern:
            raise OutboundRefused(
                f"Refused {original}: its name matches {pattern!r}, which usually holds "
                "secrets. Copy the parts you need into another file and pass that instead."
            )
    if git_ignored(resolved):
        raise OutboundRefused(
            f"Refused {original}: the repository's .gitignore ignores it, so it may hold "
            "local-only settings or keys. Pass a tracked file instead."
        )


def check_file(path: str | Path) -> Path:
    """The resolved file, if it may be sent to a Google service; raises otherwise."""
    original = Path(path).expanduser()
    resolved = check_root(original)
    _check_name_and_ignore(resolved, original)
    return resolved


def check_folder(path: str | Path) -> Path:
    """The resolved folder, if it may be handed to the Antigravity CLI; raises otherwise.

    The folder itself must pass the same checks as a file. Files inside it are
    covered by the Antigravity read_file deny rules (see agy.SESSION_SETTINGS).
    """
    return check_file(path)


def check_files(paths: Iterable[str | Path]) -> list[Path]:
    return [check_file(p) for p in paths]
