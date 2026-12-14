"""Isolated git worktrees for gemini_code, so Gemini never edits the user's checkout.

gemini_code only runs on a git repository whose working tree is clean. It adds
a new worktree on a new branch (`gemini-code/<repo>-<time>-<id>`) under the
server's config folder, lets Gemini edit there, and returns the diff. The
user's own checkout, its current branch and its uncommitted state are never
touched. A worktree holds only tracked files, so git-ignored local files such as
.env are not even present where Gemini works.
"""

from __future__ import annotations

import asyncio
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from .config import config_dir

BRANCH_PREFIX = "gemini-code/"
MAX_DIFF_CHARS = 30_000


class WorktreeError(RuntimeError):
    pass


def worktrees_dir() -> Path:
    return config_dir() / "worktrees"


async def git(*args: str, cwd: Path) -> str:
    """Runs git and returns its stdout; raises WorktreeError with stderr on failure."""
    exe = shutil.which("git")
    if not exe:
        raise WorktreeError("gemini_code needs git, which was not found.")
    process = await asyncio.create_subprocess_exec(
        exe,
        *args,
        cwd=str(cwd),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await process.communicate()
    if process.returncode != 0:
        message = err.decode("utf-8", errors="replace").strip()
        raise WorktreeError(f"git {' '.join(args[:2])} failed: {message[:500]}")
    return out.decode("utf-8", errors="replace")


@dataclass
class Worktree:
    repo: Path
    """The user's repository (its top folder)."""
    path: Path
    """The worktree Gemini edits."""
    branch: str
    cwd: Path
    """Where agy runs: the same subfolder of the worktree as the folder asked for."""


async def create(folder: Path) -> Worktree:
    """A new worktree of `folder`'s repository at HEAD, on a new branch.

    Refuses a folder that is not in a git repository, and a repository with
    uncommitted or untracked changes (they would not be in the worktree, and the
    user should see exactly which changes are Gemini's).
    """
    folder = folder.resolve()
    try:
        top = Path((await git("rev-parse", "--show-toplevel", cwd=folder)).strip()).resolve()
    except WorktreeError:
        raise WorktreeError(
            f"{folder} is not in a git repository. gemini_code only works on a git "
            "repository, so its changes stay on a separate branch you can review."
        ) from None
    try:
        await git("rev-parse", "--verify", "-q", "HEAD", cwd=top)
    except WorktreeError:
        raise WorktreeError(f"{top} has no commits yet; commit once, then try again.") from None
    status = (await git("status", "--porcelain", cwd=top)).strip()
    if status:
        sample = "\n".join(status.splitlines()[:10])
        raise WorktreeError(
            f"{top} has uncommitted changes; commit or stash them first, so Gemini's "
            f"changes can be reviewed on their own:\n{sample}"
        )
    name = f"{top.name}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    branch = BRANCH_PREFIX + name
    path = worktrees_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    await git("worktree", "add", "-q", "-b", branch, str(path), "HEAD", cwd=top)
    return Worktree(repo=top, path=path, branch=branch, cwd=path / folder.relative_to(top))


async def reopen(path: str | Path) -> Worktree:
    """An existing gemini_code worktree, to continue a task in it."""
    root = worktrees_dir().resolve()
    path = Path(path).expanduser().resolve()
    if root not in path.parents or not path.is_dir():
        raise WorktreeError(f"{path} is not a worktree made by gemini_code (under {root}).")
    top = Path((await git("rev-parse", "--show-toplevel", cwd=path)).strip()).resolve()
    if top != path:
        raise WorktreeError(f"{path} is not a gemini_code worktree.")
    branch = (await git("rev-parse", "--abbrev-ref", "HEAD", cwd=path)).strip()
    if not branch.startswith(BRANCH_PREFIX):
        raise WorktreeError(f"{path} is not on a gemini-code/ branch.")
    common = await git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=path)
    repo = Path(common.strip()).resolve().parent
    return Worktree(repo=repo, path=path, branch=branch, cwd=path)


async def diff(tree: Worktree) -> tuple[str, str]:
    """(stat, diff) of everything Gemini changed in the worktree, new files included."""
    await git("add", "-A", cwd=tree.path)  # the worktree's own index, not the user's
    stat = (await git("diff", "--cached", "--stat", "HEAD", cwd=tree.path)).strip()
    patch = await git("diff", "--cached", "HEAD", cwd=tree.path)
    if len(patch) > MAX_DIFF_CHARS:
        patch = (
            patch[:MAX_DIFF_CHARS]
            + f"\n... (diff cut at {MAX_DIFF_CHARS} characters; run `git -C {tree.path} "
            "diff --cached HEAD` for the rest)"
        )
    return stat, patch


async def remove(tree: Worktree) -> None:
    """Removes a worktree and its branch (used when Gemini changed nothing)."""
    await git("worktree", "remove", "--force", str(tree.path), cwd=tree.repo)
    await git("branch", "-D", tree.branch, cwd=tree.repo)


def report(tree: Worktree, stat: str, patch: str) -> str:
    return (
        f"Gemini's changes are on branch {tree.branch}, in the worktree {tree.path}. "
        f"Your checkout at {tree.repo} and its current branch were not touched.\n\n"
        f"{stat}\n\n```diff\n{patch}\n```\n\n"
        "Review the diff and run the tests in the worktree. To keep the changes: "
        f'`git -C {tree.path} commit -m "..."`, then merge or cherry-pick {tree.branch}. '
        f'To continue the task, call gemini_code again with worktree="{tree.path}". '
        f"To discard: `git -C {tree.repo} worktree remove --force {tree.path} && "
        f"git -C {tree.repo} branch -D {tree.branch}`."
    )
