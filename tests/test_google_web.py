from mcp.server.mcpserver import MCPServer

from gemini_pro_mcp import google_web
from gemini_pro_mcp.config import Settings


def text_of(result):
    content = result[0] if isinstance(result, tuple) else result
    if hasattr(content, "content"):
        content = content.content
    return content[0].text


class NoBrowser:
    def __init__(self, *args):
        raise AssertionError("opened the browser")


async def test_gemini_app_reports_missing_files_before_opening_the_browser(tmp_path, monkeypatch):
    monkeypatch.setattr(google_web, "Tab", NoBrowser)
    mcp = MCPServer("test")
    google_web.register(mcp, Settings.from_env())
    files = [str(tmp_path / "missing.png")]
    out = text_of(await mcp.call_tool("gemini_app", {"prompt": "Describe it", "files": files}))
    assert out.startswith("Error: Files not found")
    assert "missing.png" in out


async def test_gemini_app_result_refuses_urls_of_other_sites(monkeypatch):
    monkeypatch.setattr(google_web, "Tab", NoBrowser)
    mcp = MCPServer("test")
    google_web.register(mcp, Settings.from_env())
    for url in ("https://docs.google.com/document/d/abc", "https://gemini.google.com/app"):
        out = text_of(await mcp.call_tool("gemini_app_result", {"chat_url": url}))
        assert out.startswith("Error: chat_url must be a Gemini app chat"), out


async def test_google_page_refuses_a_site_outside_the_allowed_list(monkeypatch):
    monkeypatch.setattr(google_web, "Tab", NoBrowser)
    mcp = MCPServer("test")
    google_web.register(mcp, Settings.from_env())
    for site in ("example.com", "accounts.google.com", "gemini.google.com/extra"):
        out = text_of(await mcp.call_tool("google_page", {"site": site}))
        assert out.startswith(f"Error: {site} is not one of the supported Google AI sites"), out


def test_check_host_normalizes_case_and_rejects_paths():
    assert google_web.check_host(" GEMINI.GOOGLE.COM ", operate=False) == "gemini.google.com"


def test_gemini_app_models_match_the_picker_names():
    from typing import get_args

    from gemini_pro_mcp import google_web

    assert set(get_args(google_web.GeminiModel)) == set(google_web.MODELS)
    assert google_web.MODELS["hydrogen"] == "4 Hydrogen"


def test_same_chat_ignores_the_query_string():
    from gemini_pro_mcp.google_web import same_chat

    a = "https://gemini.google.com/app/fab654696e270a6b?hl=en"
    assert same_chat(a, "https://gemini.google.com/app/fab654696e270a6b")
    assert not same_chat(a, "https://gemini.google.com/app/38a660e5fd1f189a?hl=en")
    assert not same_chat(a, "https://gemini.google.com/app?hl=en")


def test_shows_prompt_matches_only_the_chat_that_holds_the_prompt():
    from gemini_pro_mcp.google_web import shows_prompt

    pie = "The two attached drawings are style references from one mascot.\n\nDraw a pie."
    assert shows_prompt(
        "pie.jpg chick.jpg You said The two attached drawings are style "
        "references from one mascot. Draw a pie.",
        pie,
    )
    assert not shows_prompt(
        "You said The attached drawing is the style and character "
        "reference: a yellow chick mascot.",
        pie,
    )


class FakeChatPage:
    """A Gemini tab that drifts back to an earlier chat after the prompt is sent."""

    def __init__(self):
        self.url = "https://gemini.google.com/app/fab654696e270a6b?hl=en"  # the old chat
        self.visited = []

    async def wait_for_timeout(self, ms):
        pass

    async def goto(self, url, wait_until=None):
        self.visited.append(url)
        self.url = url

    async def evaluate(self, script):
        if "38a660e5fd1f189a" in self.url:  # our chat: our prompt and its answer
            return {"count": 1, "text": "Pie sheet", "media": [], "query": "You said Draw a pie"}
        return {"count": 1, "text": "Chick sheet", "media": [], "query": "You said Draw a chick"}

    def locator(self, selector):
        class NoStop:
            async def count(self):
                return 0

        return NoStop()


async def test_wait_for_answer_goes_back_to_the_prompts_own_chat():
    from gemini_pro_mcp.google_web import wait_for_answer

    page = FakeChatPage()
    ours = "https://gemini.google.com/app/38a660e5fd1f189a?hl=en"
    state = await wait_for_answer(page, 0, 30, "Draw a pie", ours)
    assert page.visited == [ours]
    assert state["done"] and state["ours"] and state["text"] == "Pie sheet"


async def test_wait_for_answer_never_takes_another_chats_answer():
    from gemini_pro_mcp.google_web import wait_for_answer

    page = FakeChatPage()  # temporary chat: no URL of our own to go back to
    state = await wait_for_answer(page, 0, 0.01, "Draw a pie", None)
    assert not state["done"] and not state["ours"]
