"""gemini_code runs Gemini in a new git worktree and never touches the user's checkout.

agy is replaced by a fake that edits files in the folder it is started in; git is real
(it runs offline on temporary repositories).
"""

import dataclasses
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from mcp.server.mcpserver import MCPServer

from gemini_pro_mcp import agy, worktree
from gemini_pro_mcp.config import Settings

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="git is not installed")


def text_of(result):
    content = result[0] if isinstance(result, tuple) else result
    if hasattr(content, "content"):
        content = content.content
    return "\n".join(getattr(c, "text", str(c)) for c in content)


def run(*args, cwd):
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture(autouse=True)
def git_identity(monkeypatch, tmp_path_factory):
    empty = tmp_path_factory.mktemp("gitconfig") / "config"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for kind in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{kind}_NAME", "test")
        monkeypatch.setenv(f"GIT_{kind}_EMAIL", "test@example.invalid")


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "project"
    path.mkdir()
    run("init", "-q", "-b", "main", cwd=path)
    (path / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    (path / "pkg").mkdir()
    (path / "pkg" / "mod.py").write_text("X = 1\n")
    (path / ".gitignore").write_text(".env\n")
    (path / ".env").write_text("SECRET=1\n")  # ignored: must not reach the worktree
    run("add", "-A", cwd=path)
    run("commit", "-q", "-m", "init", cwd=path)
    return path


@pytest.fixture
def server(monkeypatch):
    seen = []

    async def fake_run(args, cwd, timeout):
        seen.append({"args": args, "cwd": Path(cwd)})
        target = Path(cwd)
        calc = next(p for p in [target / "calc.py", target.parent / "calc.py"] if p.exists())
        calc.write_text(calc.read_text().replace("a - b", "a + b"))
        (target / "test_new.py").write_text("def test_x():\n    pass\n")
        answer = {"status": "SUCCESS", "response": "fixed add", "conversation_id": "c"}
        return json.dumps(answer), ""

    monkeypatch.setattr(agy, "run_agy_capture", fake_run)
    mcp = MCPServer("test")
    agy.register(mcp, dataclasses.replace(Settings.from_env(), agy_path="agy"))
    return mcp, seen


async def test_changes_land_in_a_new_worktree_and_branch(repo, server):
    mcp, seen = server
    out = text_of(await mcp.call_tool("gemini_code", {"task": "fix add", "folder": str(repo)}))
    assert "fixed add" in out
    cwd = seen[0]["cwd"]
    assert worktree.worktrees_dir().resolve() in cwd.resolve().parents
    assert seen[0]["args"][seen[0]["args"].index("--mode") + 1] == "accept-edits"
    # The user's checkout: same branch, same file, nothing uncommitted.
    assert run("rev-parse", "--abbrev-ref", "HEAD", cwd=repo).strip() == "main"
    assert "a - b" in (repo / "calc.py").read_text()
    assert run("status", "--porcelain", cwd=repo) == ""
    assert not (repo / "test_new.py").exists()
    # The diff came back, including the new file.
    assert "-    return a - b" in out and "+    return a + b" in out
    assert "test_new.py" in out
    branches = run("branch", "--list", "gemini-code/*", cwd=repo)
    assert branches.strip() and branches.strip().split()[-1] in out
    # Ignored files (e.g. .env) are not in the worktree at all.
    assert not (cwd / ".env").exists()


async def test_a_subfolder_maps_to_the_same_subfolder_of_the_worktree(repo, server):
    mcp, seen = server
    await mcp.call_tool("gemini_code", {"task": "t", "folder": str(repo / "pkg")})
    assert seen[0]["cwd"].name == "pkg"
    assert seen[0]["cwd"].parent != repo


async def test_a_dirty_repository_is_refused(repo, server):
    mcp, seen = server
    (repo / "calc.py").write_text("changed\n")
    out = text_of(await mcp.call_tool("gemini_code", {"task": "t", "folder": str(repo)}))
    assert out.startswith("Error:") and "uncommitted changes" in out and "calc.py" in out
    (repo / "calc.py").write_text("def add(a, b):\n    return a - b\n")
    (repo / "untracked.txt").write_text("x")
    out = text_of(await mcp.call_tool("gemini_code", {"task": "t", "folder": str(repo)}))
    assert "uncommitted changes" in out and "untracked.txt" in out
    assert seen == []


async def test_no_changes_removes_the_worktree_and_branch(repo, monkeypatch):
    async def idle(args, cwd, timeout):
        return json.dumps({"status": "SUCCESS", "response": "nothing to do"}), ""

    monkeypatch.setattr(agy, "run_agy_capture", idle)
    mcp = MCPServer("test")
    agy.register(mcp, dataclasses.replace(Settings.from_env(), agy_path="agy"))
    out = text_of(await mcp.call_tool("gemini_code", {"task": "t", "folder": str(repo)}))
    assert "changed no files" in out
    assert run("branch", "--list", "gemini-code/*", cwd=repo).strip() == ""
    assert run("worktree", "list", cwd=repo).count("\n") == 1


async def test_continue_in_the_same_worktree(repo, server):
    mcp, seen = server
    await mcp.call_tool("gemini_code", {"task": "t", "folder": str(repo)})
    first = seen[0]["cwd"]
    out = text_of(
        await mcp.call_tool(
            "gemini_code", {"task": "more", "folder": str(repo), "worktree": str(first)}
        )
    )
    assert seen[1]["cwd"] == first.resolve()
    assert "+    return a + b" in out  # the cumulative diff


async def test_only_gemini_code_worktrees_can_be_continued(repo, server, tmp_path):
    mcp, seen = server
    out = text_of(
        await mcp.call_tool(
            "gemini_code", {"task": "t", "folder": str(repo), "worktree": str(repo)}
        )
    )
    assert out.startswith("Error:") and "not a worktree made by gemini_code" in out
    assert seen == []


async def test_folder_outside_allowed_roots_is_refused(repo, server, monkeypatch, tmp_path):
    mcp, seen = server
    monkeypatch.setenv("GEMINI_PRO_ALLOWED_ROOTS", str(tmp_path / "elsewhere"))
    out = text_of(await mcp.call_tool("gemini_code", {"task": "t", "folder": str(repo)}))
    assert "GEMINI_PRO_ALLOWED_ROOTS" in out
    assert seen == []
