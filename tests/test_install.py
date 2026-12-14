import asyncio
import dataclasses
import json

import pytest

from gemini_pro_mcp import install
from gemini_pro_mcp.config import Settings

COMMAND = "uvx"
ARGS = ["--from", "gemini-pro-mcp[flow] @ git+https://example.com/repo", "gemini-pro-mcp"]
ENV = {"GEMINI_PRO_ENABLE_BROWSER": "1"}

CODEX = """\
model = "gpt-5"

[mcp_servers.rea]
command = "npx"
args = ["-y", "rea"]

[mcp_servers.gemini-pro]
command = "old"
args = []

[mcp_servers.gemini-pro.env]
OLD = "1"

[mcp_servers.stitch]
url = "https://stitch.example"
"""


def test_codex_config_replaces_only_this_server():
    text = install.codex_config(CODEX, "gemini-pro", COMMAND, ARGS, ENV)
    assert 'command = "old"' not in text and "OLD" not in text
    assert text.count("[mcp_servers.rea]") == 1 and text.count("[mcp_servers.stitch]") == 1
    assert 'model = "gpt-5"' in text
    assert '[mcp_servers."gemini-pro"]' in text
    assert '"gemini-pro-mcp[flow] @ git+https://example.com/repo"' in text
    assert f"tool_timeout_sec = {install.TOOL_TIMEOUT_SECONDS}" in text
    assert 'GEMINI_PRO_ENABLE_BROWSER = "1"' in text
    # Running setup again replaces its own (quoted) tables instead of adding more.
    again = install.codex_config(text, "gemini-pro", COMMAND, ARGS, {})
    assert again.count('[mcp_servers."gemini-pro"]') == 1
    assert "GEMINI_PRO_ENABLE_BROWSER" not in again


def test_codex_config_keeps_comment_of_next_table():
    old = install.codex_config("", "gemini-pro", COMMAND, ARGS, {})
    old += '\n# Docs search, added by hand\n[mcp_servers.docs]\ncommand = "docs"\n'
    text = install.codex_config(old, "gemini-pro", COMMAND, ARGS, {})
    assert "# Docs search, added by hand\n[mcp_servers.docs]" in text
    assert text.count('[mcp_servers."gemini-pro"]') == 1


def test_codex_config_escapes_windows_paths():
    text = install.codex_config("", "gemini-pro", r"C:\Users\me\uv.exe", [], {})
    assert text.startswith('[mcp_servers."gemini-pro"]')
    assert r'command = "C:\\Users\\me\\uv.exe"' in text


def test_gemini_settings_keep_other_keys():
    old = json.dumps({"theme": "dark", "mcpServers": {"other": {"command": "x"}}})
    data = json.loads(install.gemini_settings(old, "gemini-pro", COMMAND, ARGS, ENV))
    assert data["theme"] == "dark" and "other" in data["mcpServers"]
    server = data["mcpServers"]["gemini-pro"]
    assert server["args"] == ARGS and server["env"] == ENV
    assert server["timeout"] == install.TOOL_TIMEOUT_SECONDS * 1000
    assert (
        "gemini-pro"
        in json.loads(install.gemini_settings("", "gemini-pro", "uvx", [], {}))["mcpServers"]
    )


def test_gemini_settings_accept_comments():
    # The Gemini CLI strips comments from settings.json before parsing it.
    old = (
        "{\n"
        "  // my theme\n"
        '  "theme": "dark", /* not "light" */\n'
        '  "url": "https://example.com//path"\n'
        "}\n"
    )
    data = json.loads(install.gemini_settings(old, "gemini-pro", COMMAND, ARGS, ENV))
    assert data["theme"] == "dark"
    assert data["url"] == "https://example.com//path"
    assert "gemini-pro" in data["mcpServers"]


def test_gemini_settings_handle_unexpected_shapes():
    data = json.loads(install.gemini_settings('{"mcpServers": null}', "g", "uvx", [], {}))
    assert data["mcpServers"]["g"]["command"] == "uvx"
    with pytest.raises(json.JSONDecodeError):
        install.gemini_settings('{"n":1/*note*/0}', "g", "uvx", [], {})
    for text in ("[]", '{"mcpServers": []}'):
        with pytest.raises(ValueError, match="not a JSON object"):
            install.gemini_settings(text, "g", "uvx", [], {})


def test_client_commands():
    claude = install.claude_commands("claude", "gemini-pro", COMMAND, ARGS, ENV)
    assert claude[0] == ["claude", "mcp", "remove", "gemini-pro", "--scope", "user"]
    assert claude[1][:6] == ["claude", "mcp", "add", "gemini-pro", "--scope", "user"]
    assert claude[1][6:9] == ["-e", "GEMINI_PRO_ENABLE_BROWSER=1", "--"]
    assert claude[1][9:] == [COMMAND, *ARGS]
    (agy,) = install.agy_commands("agy", "gemini-pro", COMMAND, ARGS, ENV)
    assert agy[:5] == ["agy", "mcp", "add", "--env", "GEMINI_PRO_ENABLE_BROWSER=1"]
    assert agy[5:7] == ["gemini-pro", "--"] and agy[7:] == [COMMAND, *ARGS]


def test_server_command(monkeypatch, tmp_path):
    monkeypatch.setattr(install.shutil, "which", lambda name: name)
    # Outside a checkout: this interpreter, never the upstream PyPI package.
    monkeypatch.setattr(install, "source_root", lambda: None)
    for browser in (False, True):
        command, args = install.server_command(browser=browser)
        assert (command, args) == (install.sys.executable, ["-m", "gemini_pro_mcp.server"])
    # From a checkout: uv run --locked, so the client gets exactly uv.lock.
    monkeypatch.setattr(install, "source_root", lambda: tmp_path)
    _, args = install.server_command(browser=True)
    assert args == [
        "--directory",
        tmp_path.as_posix(),
        "run",
        "--locked",
        "--extra",
        "flow",
        "gemini-pro-mcp",
    ]


def test_pip_only_setup_registers_current_interpreter(monkeypatch):
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    assert install.server_command(False) == (
        install.sys.executable,
        ["-m", "gemini_pro_mcp.server"],
    )


def test_setup_writes_file_clients(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    monkeypatch.setattr(install, "run_checks", lambda settings, live_flow=False: [])
    monkeypatch.setattr(install, "source_root", lambda: None)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".gemini").mkdir()
    (tmp_path / ".gemini" / "settings.json").write_text('{"theme": "dark"}')
    settings = dataclasses.replace(
        Settings.from_env(), agy_path=None, flow_profile_dir=tmp_path / "profile"
    )

    def run(**changes):
        options = dict(
            clients=list(install.CLIENTS),
            name="gemini-pro",
            browser=True,
            auto_approve=False,
            dry_run=False,
            home=tmp_path,
        )
        return install.setup(settings, **{**options, **changes})

    assert run(dry_run=True) == 0
    assert not (tmp_path / ".codex" / "config.toml").exists()  # a dry run changes nothing
    assert run() == 0
    out = capsys.readouterr().out
    assert "Claude Code not found" in out and "flow-login" in out
    assert "GEMINI_PRO_ENABLE_BROWSER" in (tmp_path / ".codex" / "config.toml").read_text()
    data = json.loads((tmp_path / ".gemini" / "settings.json").read_text())
    assert data["theme"] == "dark" and "gemini-pro" in data["mcpServers"]
    backup = tmp_path / ".gemini" / "settings.json.bak"
    assert backup.read_text() == '{"theme": "dark"}'
    assert run() == 0
    assert backup.read_text() == '{"theme": "dark"}'


def test_setup_without_clients_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    monkeypatch.setattr(install, "run_checks", lambda settings, live_flow=False: [])
    monkeypatch.delenv("CODEX_HOME", raising=False)
    settings = dataclasses.replace(Settings.from_env(), agy_path=None)
    code = install.setup(
        settings,
        clients=list(install.CLIENTS),
        name="gemini-pro",
        browser=False,
        auto_approve=False,
        dry_run=False,
        home=tmp_path,
    )
    assert code == 1


def test_setup_reports_partial_registration(monkeypatch, tmp_path):
    def register(client, **kwargs):
        return (True, "added") if client == "codex" else (False, "invalid settings")

    monkeypatch.setattr(install, "install_client", register)
    monkeypatch.setattr(install, "run_checks", lambda settings: [])
    assert (
        install.setup(
            Settings.from_env(),
            clients=["codex", "gemini"],
            name="test",
            browser=False,
            auto_approve=False,
            dry_run=False,
            home=tmp_path,
        )
        == 1
    )


def test_key_check(monkeypatch):
    monkeypatch.delenv("JULES_API_KEY", raising=False)
    missing = install.key_check("Jules", ("JULES_API_KEY",), "jules tools", "https://x")
    assert missing.ok is None and "JULES_API_KEY=" in missing.detail
    monkeypatch.setenv("JULES_API_KEY", "secret")
    found = install.key_check("Jules", ("JULES_API_KEY",), "jules tools", "https://x")
    assert found.ok is True and "secret" not in found.detail


def test_flow_live_check_reports_an_error_without_a_message(monkeypatch):
    from gemini_pro_mcp.flow import tools

    class Hanging:
        def __init__(self, settings):
            pass

        async def __aenter__(self):
            raise TimeoutError()

        async def __aexit__(self, *exc):
            return False

    monkeypatch.setattr(tools, "Flow", Hanging)
    check = asyncio.run(install.flow_live_check(Settings.from_env()))
    assert (check.ok, check.detail) == (False, "TimeoutError")


def test_run_commands_reports_a_hanging_client(monkeypatch):
    def hang(command, **kwargs):
        raise install.subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(install.subprocess, "run", hang)
    ok, detail = install.run_commands([["claude", "mcp", "add", "x"]], dry_run=False)
    assert ok is False
    assert "timed out" in detail and "add it by hand: claude mcp add x" in detail


def test_setup_writes_cursor_claude_desktop_and_windsurf(monkeypatch, tmp_path):
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    monkeypatch.setattr(install, "run_checks", lambda settings, live_flow=False: [])
    monkeypatch.setattr(install, "source_root", lambda: None)
    monkeypatch.delenv("CODEX_HOME", raising=False)

    cursor_dir = tmp_path / ".cursor"
    cursor_dir.mkdir()
    (cursor_dir / "mcp.json").write_text('{"mcpServers": {"existing": {"command": "x"}}}')

    claude_cfg = install.claude_desktop_config_path(tmp_path)
    claude_cfg.parent.mkdir(parents=True)
    claude_cfg.write_text('{"mcpServers": {}}')

    windsurf_dir = tmp_path / ".codeium" / "windsurf"
    windsurf_dir.mkdir(parents=True)

    settings = dataclasses.replace(Settings.from_env(), agy_path=None)
    code = install.setup(
        settings,
        clients=["cursor", "claude-desktop", "windsurf"],
        name="gemini-pro",
        browser=True,
        auto_approve=False,
        dry_run=False,
        home=tmp_path,
    )
    assert code == 0

    cursor_data = json.loads((cursor_dir / "mcp.json").read_text())
    assert "existing" in cursor_data["mcpServers"]
    assert "gemini-pro" in cursor_data["mcpServers"]
    assert "timeout" not in cursor_data["mcpServers"]["gemini-pro"]
    assert cursor_data["mcpServers"]["gemini-pro"]["env"] == {"GEMINI_PRO_ENABLE_BROWSER": "1"}

    claude_data = json.loads(claude_cfg.read_text())
    assert "gemini-pro" in claude_data["mcpServers"]

    windsurf_data = json.loads((windsurf_dir / "mcp_config.json").read_text())
    assert "gemini-pro" in windsurf_data["mcpServers"]


def test_antigravity_without_cli_preserves_existing_desktop_servers(tmp_path, monkeypatch):
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    settings = dataclasses.replace(Settings.from_env(), agy_path=None)
    params = dict(
        name="gemini-pro",
        command="uvx",
        args=["gemini-pro-mcp"],
        env={},
        settings=settings,
        home=tmp_path,
        dry_run=False,
    )
    path = tmp_path / ".gemini" / "config" / "mcp_config.json"
    path.parent.mkdir(parents=True)
    assert install.install_client("agy", **params)[0] is None
    path.write_text('{"mcpServers":{"other":{"command":"other"}}}')
    assert install.install_client("agy", **params)[0] is True
    assert set(json.loads(path.read_text())["mcpServers"]) == {"other", "gemini-pro"}


def test_claude_desktop_config_path_per_os(tmp_path):
    assert (
        install.claude_desktop_config_path(tmp_path, platform="darwin")
        == tmp_path / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    )
    assert (
        install.claude_desktop_config_path(tmp_path, platform="win32")
        == tmp_path / "AppData" / "Roaming" / "Claude" / "claude_desktop_config.json"
    )
    assert (
        install.claude_desktop_config_path(tmp_path, platform="linux")
        == tmp_path / ".config" / "Claude" / "claude_desktop_config.json"
    )


def test_auth_saves_keys_and_never_echoes_secrets(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".env"
    env.write_text("# header\nEXISTING=1\n", encoding="utf-8")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("JULES_API_KEY", raising=False)
    answers = iter(["", "secret-gemini-123"])

    code = install.auth(env, prompt_secret=lambda _prompt: next(answers))

    assert code == 0
    out = capsys.readouterr().out
    assert "need NO API key" in out
    assert "secret-gemini-123" not in out
    assert "Saved GEMINI_API_KEY" in out
    content = env.read_text(encoding="utf-8")
    assert "# header" in content and "EXISTING=1" in content
    assert "GEMINI_API_KEY=secret-gemini-123" in content
    assert "JULES_API_KEY" not in content


def test_auth_handles_keyboard_interrupt(tmp_path):
    def cancel(_prompt):
        raise KeyboardInterrupt()

    assert install.auth(tmp_path / ".env", prompt_secret=cancel) == 1
    assert not (tmp_path / ".env").exists()
