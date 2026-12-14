"""Tool annotations tell clients honestly which tools spend, edit or send data,
and the plugin's instructions ask the user before anything is sent."""

import dataclasses
from pathlib import Path

from gemini_pro_mcp.config import Settings
from gemini_pro_mcp.server import build_server

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "gemini-pro"

SPENDING = {"flow_make_video", "flow_generate", "flow_approve", "video_generate"}
SPENDING |= {"video_edit", "image_generate", "google_act"}


async def tools_by_name():
    settings = dataclasses.replace(Settings.from_env(), flow_enabled=True)
    return {t.name: t for t in await build_server(settings).list_tools()}


async def test_spending_tools_are_marked_destructive_and_open_world():
    tools = await tools_by_name()
    for name in SPENDING:
        a = tools[name].annotations
        assert a.read_only_hint is False and a.destructive_hint is True, name
        assert a.open_world_hint is True and a.title, name


async def test_editing_and_sending_tools_are_not_read_only():
    tools = await tools_by_name()
    code = tools["gemini_code"].annotations
    assert code.read_only_hint is False and code.open_world_hint is True
    assert "worktree" in code.title
    for name in ("jules_start", "jules_approve_plan", "notebook_create", "notebook_add_sources"):
        assert tools[name].annotations.read_only_hint is False, name
    # Read-only for the machine, but the prompt leaves it: say so.
    assert "Google" in tools["gemini_ask"].annotations.title


def test_plugin_instructions_ask_before_sending():
    skill = (PLUGIN / "skills" / "gemini-pro" / "SKILL.md").read_text(encoding="utf-8")
    assert "Ask before sending anything to Google" in skill
    for command in sorted((PLUGIN / "commands").glob("*.md")):
        text = command.read_text(encoding="utf-8")
        assert "yes" in text and ("Ask first" in text or "wait for a yes" in text), command.name
        assert "uvx gemini-pro-mcp" not in text, command.name
