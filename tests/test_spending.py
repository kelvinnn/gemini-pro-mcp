"""Spending caps, the ledger, Flow approval and the paid media caps (all offline)."""

import base64
import dataclasses
import json
import stat
import sys
import types

import pytest
from mcp.server.mcpserver import MCPServer

from gemini_pro_mcp import audit, media, spending
from gemini_pro_mcp.config import Settings
from gemini_pro_mcp.flow import tools as flow_tools
from gemini_pro_mcp.flow.browser import FlowError


def text_of(result):
    content = result[0] if isinstance(result, tuple) else result
    if hasattr(content, "content"):
        content = content.content
    return content[0].text


def settings(**changes):
    return dataclasses.replace(Settings.from_env(), **changes)


# -- ledger ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, credits",
    [
        ("Generate 1 video, costing 12 credits?", 12),
        ("This will cost 1,200 credits. Approve?", 1200),
        ("Make 2 images (costs: 4 credits)", 4),
        ("You have 980 credits left. Generate for 20 credits?", 980),  # errs high
        ("Generate a video?", None),
    ],
)
def test_parse_flow_credits(text, credits):
    assert spending.parse_flow_credits(text) == credits


def test_charges_add_up_and_the_daily_cap_refuses():
    s = settings(flow_max_credits_per_call=50, flow_max_credits_per_day=60)
    spending.charge(s, spending.FLOW, 30, tool="flow_approve")
    spending.charge(s, spending.FLOW, 30, tool="flow_approve")
    assert spending.spent_today(spending.FLOW) == 60
    with pytest.raises(spending.SpendingRefused, match="GEMINI_PRO_FLOW_MAX_CREDITS_PER_DAY"):
        spending.charge(s, spending.FLOW, 1, tool="flow_approve")
    assert spending.spent_today(spending.FLOW) == 60  # the refused charge is not recorded
    # Media dollars are counted apart from Flow credits.
    spending.charge(s, spending.MEDIA, 1.5, tool="image_generate")
    assert spending.spent_today(spending.MEDIA) == 1.5


def test_per_call_cap_refuses_before_recording():
    s = settings(flow_max_credits_per_call=10)
    with pytest.raises(spending.SpendingRefused, match="GEMINI_PRO_FLOW_MAX_CREDITS_PER_CALL"):
        spending.charge(s, spending.FLOW, 12, tool="flow_generate")
    assert spending.spent_today(spending.FLOW) == 0


def test_ledger_is_private_and_charges_are_audited():
    spending.charge(settings(), spending.FLOW, 12, tool="flow_approve", estimated=True)
    path = spending.ledger_path()
    data = json.loads(path.read_text())
    assert list(data.values())[0] == {"flow_credits": 12}
    if sys.platform != "win32":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    entry = json.loads(audit.log_path().read_text().splitlines()[-1])
    assert entry["tool"] == "flow_approve"
    assert entry["spent"] == {"flow_credits": 12, "estimated": True}


def test_cap_settings_come_from_the_environment(monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_PRO_FLOW_MAX_CREDITS_PER_CALL", "40")
    monkeypatch.setenv("GEMINI_PRO_MEDIA_MAX_USD_PER_DAY", "2.5")
    monkeypatch.setenv("GEMINI_PRO_FLOW_MAX_CREDITS_PER_DAY", "-3")
    s = Settings.from_env()
    assert s.flow_max_credits_per_call == 40
    assert s.media_max_usd_per_day == 2.5
    assert s.flow_max_credits_per_day == 300  # invalid: default, with a warning
    assert "GEMINI_PRO_FLOW_MAX_CREDITS_PER_DAY" in capsys.readouterr().err


# -- Flow approval -------------------------------------------------------------------


class FakeRadio:
    def __init__(self, clicks):
        self.clicks = clicks
        self.first = self

    async def click(self):
        self.clicks.append("approve")


class FakePermission:
    def __init__(self, text, clicks):
        self.text, self.clicks = text, clicks

    async def inner_text(self):
        return self.text

    def locator(self, selector):
        return FakeRadio(self.clicks)


def fake_flow(s, question, clicks):
    flow = flow_tools.Flow(s)

    async def pending():
        return FakePermission(question, clicks)

    async def no_media(timeout=0):
        return []

    async def collect(*args):
        return []

    async def reply():
        return ""

    count = types.SimpleNamespace(count=lambda: _zero())
    flow.page = types.SimpleNamespace(locator=lambda selector: count)
    flow.pending_permission = pending
    flow.wait_for_media = no_media
    flow.collect_new = collect
    flow.last_reply = reply
    return flow


async def _zero():
    return 0


async def test_flow_approve_charges_the_price_flow_states(tmp_path):
    clicks = []
    flow = fake_flow(settings(), "1 video generation, costing 12 credits?", clicks)
    await flow.approve(tmp_path, "x", 1, tool="flow_approve")
    assert clicks == ["approve"]
    assert spending.spent_today(spending.FLOW) == 12


async def test_flow_approve_refuses_over_the_cap_without_clicking(tmp_path):
    clicks = []
    flow = fake_flow(settings(flow_max_credits_per_call=10), "costing 12 credits?", clicks)
    with pytest.raises(FlowError, match="per-call cap"):
        await flow.approve(tmp_path, "x", 1, tool="flow_generate")
    assert clicks == []
    assert spending.spent_today(spending.FLOW) == 0


async def test_flow_approve_stops_at_the_job_budget(tmp_path):
    clicks = []
    flow = fake_flow(settings(), "costing 12 credits?", clicks)
    budget = {"limit": 20, "spent": 12}
    with pytest.raises(FlowError, match="approved for this job"):
        await flow.approve(tmp_path, "x", 1, tool="flow_make_video", budget=budget)
    assert clicks == [] and budget["spent"] == 12


async def test_flow_approve_assumes_a_price_when_flow_states_none(tmp_path):
    clicks = []
    flow = fake_flow(settings(), "Generate it?", clicks)
    await flow.approve(tmp_path, "x", 1, tool="flow_approve")
    assert spending.spent_today(spending.FLOW) == spending.FLOW_FALLBACK_CREDITS


@pytest.fixture
def flow_server(monkeypatch):
    started = []

    async def fake_run_job(s, job):
        started.append(job)

    monkeypatch.setattr(flow_tools, "run_job", fake_run_job)
    monkeypatch.setattr(flow_tools, "JOBS", {})

    def make(**changes):
        mcp = MCPServer("test")
        flow_tools.register(mcp, settings(**changes))
        return mcp

    return make, started


async def test_flow_make_video_asks_before_spending(flow_server):
    make, started = flow_server
    mcp = make(auto_approve=False)
    out = text_of(
        await mcp.call_tool("flow_make_video", {"prompt": "a tram", "duration_seconds": 16})
    )
    assert "Nothing has been spent" in out and "approved_credits=24" in out
    assert started == [] and flow_tools.JOBS == {}


async def test_flow_make_video_runs_with_enough_approved_credits(flow_server):
    make, started = flow_server
    mcp = make(auto_approve=False)
    out = text_of(
        await mcp.call_tool(
            "flow_make_video",
            {"prompt": "a tram", "duration_seconds": 16, "approved_credits": 10},
        )
    )
    assert out.startswith("Error:") and "below the estimate" in out
    out = text_of(
        await mcp.call_tool(
            "flow_make_video",
            {"prompt": "a tram", "duration_seconds": 16, "approved_credits": 30},
        )
    )
    assert "Started job" in out
    await _settle()
    assert started[0]["budget"] == {"limit": 30, "spent": 0}


async def test_flow_make_video_refuses_a_job_over_the_per_call_cap(flow_server):
    make, started = flow_server
    mcp = make(auto_approve=True, flow_max_credits_per_call=50)
    out = text_of(await mcp.call_tool("flow_make_video", {"prompt": "x", "duration_seconds": 120}))
    assert out.startswith("Error:") and "per-call cap" in out
    assert started == []


async def test_flow_make_video_pre_approved_stays_within_the_cap(flow_server):
    make, started = flow_server
    mcp = make(auto_approve=True, flow_max_credits_per_call=100)
    out = text_of(await mcp.call_tool("flow_make_video", {"prompt": "x", "duration_seconds": 8}))
    assert "Started job" in out
    await _settle()
    assert started[0]["budget"]["limit"] == 100


async def _settle():
    import asyncio

    for _ in range(3):
        await asyncio.sleep(0)


# -- paid media ----------------------------------------------------------------------


def fake_client(created):
    image = types.SimpleNamespace(
        data=base64.b64encode(b"\x89PNG").decode(), uri=None, mime_type="image/png"
    )

    async def create(**request):
        created.append(request)
        return types.SimpleNamespace(id="i1", status="completed", output_image=image, errors=None)

    return types.SimpleNamespace(
        aio=types.SimpleNamespace(interactions=types.SimpleNamespace(create=create))
    )


async def test_image_generate_records_its_estimated_cost(tmp_path):
    created = []
    mcp = MCPServer("test")
    m = media.register(mcp, settings(output_dir=tmp_path))
    m._client = fake_client(created)
    out = text_of(await mcp.call_tool("image_generate", {"prompt": "an icon"}))
    assert out.startswith("Saved:")
    assert spending.spent_today(spending.MEDIA) == pytest.approx(0.034)


async def test_media_caps_refuse_before_any_api_call(tmp_path):
    created = []
    mcp = MCPServer("test")
    m = media.register(
        mcp,
        settings(output_dir=tmp_path, media_max_usd_per_call=0.5, media_max_usd_per_day=0.05),
    )
    m._client = fake_client(created)
    out = text_of(await mcp.call_tool("video_generate", {"prompt": "a tram"}))
    assert out.startswith("Error:") and "GEMINI_PRO_MEDIA_MAX_USD_PER_CALL" in out
    out = text_of(
        await mcp.call_tool("image_generate", {"prompt": "x", "model": "gemini-3-pro-image"})
    )
    assert "GEMINI_PRO_MEDIA_MAX_USD_PER_DAY" in out
    out = text_of(await mcp.call_tool("video_edit", {"instruction": "x", "previous_id": "i0"}))
    assert "per-call cap" in out
    assert created == []
    assert spending.spent_today(spending.MEDIA) == 0
