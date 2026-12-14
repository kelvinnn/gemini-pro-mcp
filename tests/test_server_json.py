"""server.json (the MCP Registry entry) must match the package it points to."""

import json
import re
from pathlib import Path

import pytest

from gemini_pro_mcp import __version__
from gemini_pro_mcp.install import TOOL_TIMEOUT_SECONDS

ROOT = Path(__file__).resolve().parents[1]


def test_server_json_matches_package():
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    project = dict(re.findall(r'^(name|version) = "([^"]+)"', pyproject, re.MULTILINE))
    assert server["version"] == project["version"] == __version__
    package = server["packages"][0]
    assert package["identifier"] == project["name"]
    assert package["version"] == project["version"]
    assert len(server["description"]) <= 100
    assert f"mcp-name: {server['name']}" in (ROOT / "README.md").read_text(encoding="utf-8")


def test_extension_and_plugin_manifests_match_package():
    """The Gemini CLI extension and the Claude Code plugin start the same package."""
    extension = json.loads((ROOT / "gemini-extension.json").read_text(encoding="utf-8"))
    plugin_dir = ROOT / "plugins" / "gemini-pro"
    plugin = json.loads((plugin_dir / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert extension["version"] == plugin["version"] == __version__
    # The fork never starts the upstream PyPI package: the Gemini CLI extension runs
    # the installed checkout with exactly the versions in uv.lock.
    assert extension["mcpServers"]["gemini-pro"] == {
        "command": "uv",
        "args": ["run", "--locked", "--project", "${extensionPath}", "gemini-pro-mcp"],
        "timeout": TOOL_TIMEOUT_SECONDS * 1000,
    }
    # The plugin starts the fork at one full commit, with dependency versions pinned
    # by constraints.txt (uvx ignores uv.lock). The commit is set after it is pushed.
    server = plugin["mcpServers"]["gemini-pro"]
    assert server["command"] == "uvx"
    assert server["args"][:2] == ["--constraints", "${CLAUDE_PLUGIN_ROOT}/constraints.txt"]
    flag, source, script = server["args"][2:]
    assert (flag, script) == ("--from", "gemini-pro-mcp")
    assert re.fullmatch(
        r"git\+https://github\.com/kelvinnn/gemini-pro-mcp@([0-9a-f]{40}|PIN_TO_A_PUSHED_COMMIT)",
        source,
    )
    listed = market["plugins"][0]
    assert listed["name"] == plugin["name"]
    assert (ROOT / listed["source"]).resolve() == plugin_dir
    assert (plugin_dir / "README.md").is_file() and (plugin_dir / "LICENSE").is_file()


def locked_versions():
    tomllib = pytest.importorskip("tomllib")  # Python 3.11+
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    return {p["name"]: p["version"] for p in lock["package"] if "version" in p}


def test_plugin_constraints_match_the_lockfile():
    locked = locked_versions()
    text = (ROOT / "plugins" / "gemini-pro" / "constraints.txt").read_text(encoding="utf-8")
    pins = dict(re.findall(r"^([A-Za-z0-9_.-]+)==([^ ;\n]+)", text, re.MULTILINE))
    assert pins, "constraints.txt has no pins"
    for name, version in pins.items():
        assert locked.get(name) == version, f"{name}=={version} is not what uv.lock has"
    # Every runtime dependency of the package itself is pinned.
    for name in ("google-genai", "httpx", "mcp", "playwright", "imageio-ffmpeg"):
        assert name in pins, name


def test_publishing_workflow_is_disabled():
    assert not (ROOT / ".github" / "workflows" / "publish.yml").exists()
    for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
        text = workflow.read_text(encoding="utf-8")
        assert "pypi" not in text.lower() and "mcp-publisher" not in text, workflow.name
