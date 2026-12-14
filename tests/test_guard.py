"""The outbound guard, the allowed roots and the audit log, all offline."""

import dataclasses
import json
import os
import shutil
import stat
import subprocess
import sys

import pytest

from gemini_pro_mcp import agy, audit, google_web, guard, media
from gemini_pro_mcp.config import Settings

needs_git = pytest.mark.skipif(not shutil.which("git"), reason="git is not installed")


def git_repo(path):
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


@pytest.mark.parametrize(
    "name",
    [
        ".env",
        ".env.local",
        "server.pem",
        "tls.KEY",
        "id_rsa",
        "id_rsa.pub",
        "id_ed25519",
        "credentials.json",
        "cert.p12",
        ".npmrc",
        ".pypirc",
        ".netrc",
    ],
)
def test_secret_names_are_refused_and_named(tmp_path, name):
    f = tmp_path / name
    f.write_text("x")
    with pytest.raises(guard.OutboundRefused) as e:
        guard.check_file(f)
    assert str(f) in str(e.value)


@pytest.mark.parametrize("name", ["main.py", "README.md", "keyboard.txt", "environment.yml"])
def test_ordinary_names_pass(tmp_path, name):
    f = tmp_path / name
    f.write_text("x")
    assert guard.check_file(f) == f.resolve()


def test_symlink_to_a_secret_is_refused(tmp_path):
    secret = tmp_path / ".env"
    secret.write_text("TOKEN=1")
    link = tmp_path / "notes.txt"
    link.symlink_to(secret)
    with pytest.raises(guard.OutboundRefused, match=r"\.env"):
        guard.check_file(link)


@needs_git
def test_gitignored_files_are_refused(tmp_path):
    repo = git_repo(tmp_path / "repo")
    (repo / ".gitignore").write_text("local-settings.yaml\nbuild/\n")
    (repo / "local-settings.yaml").write_text("password: x")
    (repo / "build").mkdir()
    (repo / "build" / "out.txt").write_text("x")
    (repo / "app.py").write_text("print(1)")
    assert guard.check_file(repo / "app.py") == (repo / "app.py").resolve()
    with pytest.raises(guard.OutboundRefused, match="local-settings.yaml"):
        guard.check_file(repo / "local-settings.yaml")
    with pytest.raises(guard.OutboundRefused, match="build"):
        guard.check_folder(repo / "build")
    assert guard.check_folder(repo) == repo.resolve()


def test_files_outside_a_repo_are_not_treated_as_ignored(tmp_path):
    f = tmp_path / "plain.txt"
    f.write_text("x")
    assert not guard.git_ignored(f)


def test_allowed_roots(tmp_path, monkeypatch):
    inside = tmp_path / "work"
    outside = tmp_path / "private"
    inside.mkdir()
    outside.mkdir()
    (inside / "a.txt").write_text("a")
    (outside / "b.txt").write_text("b")
    monkeypatch.setenv("GEMINI_PRO_ALLOWED_ROOTS", str(inside))
    assert guard.check_file(inside / "a.txt") == (inside / "a.txt").resolve()
    with pytest.raises(guard.OutboundRefused, match="GEMINI_PRO_ALLOWED_ROOTS") as e:
        guard.check_file(outside / "b.txt")
    assert "b.txt" in str(e.value)
    with pytest.raises(guard.OutboundRefused):
        guard.check_folder(outside)
    # A symlink inside the root that points outside it is resolved first.
    (inside / "escape.txt").symlink_to(outside / "b.txt")
    with pytest.raises(guard.OutboundRefused, match="b.txt"):
        guard.check_file(inside / "escape.txt")
    # Several roots, separated like PATH.
    monkeypatch.setenv("GEMINI_PRO_ALLOWED_ROOTS", os.pathsep.join([str(inside), str(outside)]))
    assert guard.check_file(outside / "b.txt")


def test_no_allowed_roots_means_no_restriction(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("x")
    assert guard.allowed_roots() == []
    assert guard.check_file(f)


@pytest.fixture
def settings(tmp_path):
    return dataclasses.replace(
        Settings.from_env(), agy_path="agy", agy_model=None, output_dir=tmp_path
    )


async def test_gemini_ask_refuses_secrets_before_agy_runs(settings, tmp_path, monkeypatch):
    calls = []

    async def fake_run(args, cwd, timeout):
        calls.append(args)
        return json.dumps({"status": "SUCCESS", "response": "ok"}), ""

    monkeypatch.setattr(agy, "run_agy_capture", fake_run)
    (tmp_path / "ok.txt").write_text("fine")
    (tmp_path / ".env.production").write_text("KEY=1")
    with pytest.raises(agy.AgyError, match=r"\.env\.production"):
        await agy.ask(
            settings, "check", paths=[str(tmp_path / "ok.txt"), str(tmp_path / ".env.production")]
        )
    assert calls == []


async def test_gemini_ask_refuses_folders_outside_allowed_roots(settings, tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_PRO_ALLOWED_ROOTS", str(tmp_path / "allowed"))
    (tmp_path / "allowed").mkdir()
    with pytest.raises(agy.AgyError, match="outside GEMINI_PRO_ALLOWED_ROOTS"):
        await agy.ask(settings, "look", paths=[str(tmp_path)])


async def test_gemini_ask_logs_paths_and_counts_not_contents(settings, tmp_path, monkeypatch):
    async def fake_run(args, cwd, timeout):
        return json.dumps({"status": "SUCCESS", "response": "ok"}), ""

    monkeypatch.setattr(agy, "run_agy_capture", fake_run)
    doc = tmp_path / "doc.txt"
    doc.write_text("TOP-SECRET-CONTENT")
    await agy.ask(settings, "PROMPT-WORDS", paths=[str(doc)])
    log = audit.log_path()
    text = log.read_text()
    assert "TOP-SECRET-CONTENT" not in text and "PROMPT-WORDS" not in text
    entry = json.loads(text.splitlines()[-1])
    assert entry["tool"] == "gemini_ask"
    assert "Antigravity" in entry["destination"]
    assert entry["files"][0]["path"] == str(doc.resolve())
    assert entry["files"][0]["chars"] == len("TOP-SECRET-CONTENT")
    assert entry["prompt_chars"] > len("PROMPT-WORDS")
    assert entry["time"]
    if sys.platform != "win32":
        assert stat.S_IMODE(log.stat().st_mode) == 0o600


def test_audit_never_raises_when_the_folder_is_unwritable(monkeypatch, tmp_path, capsys):
    blocker = tmp_path / "file"
    blocker.write_text("")
    monkeypatch.setenv("GEMINI_PRO_CONFIG_DIR", str(blocker / "sub"))
    audit.record("t", "d")
    assert "could not write the audit log" in capsys.readouterr().err


def test_media_uploads_pass_the_guard(tmp_path):
    key = tmp_path / "id_rsa.png"
    key.write_bytes(b"\x89PNG")
    with pytest.raises(media.MediaError, match="id_rsa.png"):
        media.image_part(str(key))
    ok = tmp_path / "photo.png"
    ok.write_bytes(b"\x89PNG")
    assert media.image_part(str(ok))["mime_type"] == "image/png"


def test_browser_uploads_pass_the_guard(tmp_path):
    secret = tmp_path / "credentials.csv"
    secret.write_text("user,pass")
    with pytest.raises(guard.OutboundRefused, match="credentials.csv"):
        google_web.local_files([str(secret)])
    ok = tmp_path / "slides.pdf"
    ok.write_text("x")
    assert google_web.local_files([str(ok)]) == [str(ok.resolve())]
