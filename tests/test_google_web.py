import pytest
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
    assert google_web.MODELS["helium"] == "Helium"


def test_gemini_app_model_labels_match_both_layouts():
    import re

    from gemini_pro_mcp.google_web import MODELS

    def picks(model, item):
        return re.search(rf"(^|\s){re.escape(MODELS[model])}(\s|$)", item)

    assert picks("hydrogen", "Everyday help 4 Hydrogen")
    assert picks("helium", "Everyday help New Helium")
    assert picks("neon", "Deeper analysis 4 Neon New")
    assert picks("neon", "Deeper analysis Neon")
    assert picks("carbon", "Code & complex work Carbon")
    assert not picks("neon", "Everyday help New Helium")


def test_prompt_box_and_menus_match_both_layouts():
    from gemini_pro_mcp.google_web import MODE_PICKER, PROMPT_BOX, TOOLS_MENU

    assert PROMPT_BOX.match("Enter a prompt for Gemini")
    assert PROMPT_BOX.match("Ask Gemini")
    assert PROMPT_BOX.match("Describe your image")
    assert not PROMPT_BOX.match("Describe a task")
    assert '"Upload & tools"' in TOOLS_MENU and '^="Open input menu"' in TOOLS_MENU
    assert '^="Open mode picker"' in MODE_PICKER and '^="Selected model"' in MODE_PICKER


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


OLD_LAYOUT = """
<user-query>first</user-query><model-response>one</model-response>
<user-query>Reply with GUAVA</user-query><model-response>GUAVA</model-response>
"""
NEW_LAYOUT = """
<section data-test-id="user-query">Reply with GUAVA<div>content_copy edit</div></section>
<section data-test-id="model-response"><div>KUMQUAT<br>DURIAN</div>
<div role="toolbar">thumb_up thumb_down content_copy</div></section>
"""


IMAGE_ANSWER = """
<section data-test-id="user-query">Reply with GUAVA</section>
<section data-test-id="model-response"><img src="https://lh3.google.com/gg-dl/x"
 style="width:300px;height:300px"><div>Edit<br>more_horiz</div>
<div role="toolbar">thumb_up</div></section>
"""


@pytest.mark.parametrize(
    ("html", "count", "text"),
    [
        (OLD_LAYOUT, 2, "GUAVA"),
        (NEW_LAYOUT, 1, "KUMQUAT\nDURIAN"),
        (IMAGE_ANSWER, 1, ""),
        ("<p>empty</p>", 0, ""),
    ],
)
def test_response_js_reads_both_layouts(html, count, text):
    """Runs RESPONSE_JS on static HTML in a local headless browser (no network)."""
    import asyncio

    playwright = pytest.importorskip("playwright.async_api")
    from gemini_pro_mcp.google_web import RESPONSE_JS, shows_prompt

    async def run():
        async with playwright.async_playwright() as p:
            browser = None
            for channel in (None, "chrome"):  # Playwright's own browser, else Chrome
                try:
                    browser = await p.chromium.launch(channel=channel)
                    break
                except Exception:
                    continue
            if browser is None:
                pytest.skip("no headless browser installed")
            page = await browser.new_page()
            await page.set_content(html)
            state = await page.evaluate(RESPONSE_JS)
            await browser.close()
            return state

    state = asyncio.run(run())
    assert state["count"] == count
    assert state["text"] == text
    if count:
        assert shows_prompt(state["query"], "Reply with GUAVA")


class FakeToggle:
    """A page whose temporary-chat button reads "Turn on" or "Turn off"."""

    def __init__(self, on: bool):
        self.on = on
        self.clicks = 0
        page = self

        class Loc:
            def __init__(self, selector):
                self.selector = selector

            async def count(self):
                return int(("Turn off" in self.selector) == page.on)

            @property
            def first(self):
                return self

            async def click(self):
                page.clicks += 1
                page.on = not page.on

        self.Loc = Loc

    def locator(self, selector):
        return self.Loc(selector)

    async def wait_for_timeout(self, ms):
        pass


@pytest.mark.parametrize(
    ("start", "want", "clicks"),
    [(False, True, 1), (True, True, 0), (True, False, 1), (False, False, 0)],
)
def test_set_temporary_only_clicks_when_the_state_differs(start, want, clicks):
    import asyncio

    from gemini_pro_mcp.google_web import set_temporary

    page = FakeToggle(start)
    asyncio.run(set_temporary(page, want))
    assert page.on == want
    assert page.clicks == clicks


class FakeMediaPage:
    """A page whose own fetch fails (CORS) and whose profile can download."""

    def __init__(self, final_url=None, status=200):
        self.requested = []
        outer = self

        class Response:
            ok = status < 400
            headers = {"content-type": "image/png"}

            def __init__(self, url):
                self.status = status
                self.url = final_url or url

            async def body(self):
                return b"PNGDATA"

        class Request:
            async def get(self, url, timeout=None):
                outer.requested.append(url)
                return Response(url)

        class Context:
            request = Request()

        self.context = Context()

    async def evaluate(self, js, src):
        raise RuntimeError("Tainted canvases may not be exported")


def test_save_media_downloads_google_hosted_images_through_the_profile(tmp_path):
    import asyncio

    from gemini_pro_mcp.google_web import Tab

    tab = Tab.__new__(Tab)
    tab.page = FakeMediaPage()
    src = "https://lh3.google.com/gg-dl/AHlF8Zd2Be9"
    path = asyncio.run(tab.save_media(src, tmp_path, "gemini-test"))
    assert path.read_bytes() == b"PNGDATA"
    assert path.suffix == ".png"
    assert tab.page.requested == [src]


@pytest.mark.parametrize(
    "src",
    [
        "https://evil.example/img.png",
        "https://lh3.google.com.evil.example/x",
        "http://lh3.google.com/gg-dl/x",
    ],
)
def test_save_media_never_downloads_other_hosts(tmp_path, src):
    import asyncio

    from gemini_pro_mcp.google_web import Tab

    tab = Tab.__new__(Tab)
    tab.page = FakeMediaPage()
    with pytest.raises(RuntimeError, match="Tainted"):
        asyncio.run(tab.save_media(src, tmp_path, "gemini-test"))
    assert tab.page.requested == []


def test_save_media_refuses_a_redirect_away_from_google(tmp_path):
    import asyncio

    from gemini_pro_mcp.flow.browser import FlowError
    from gemini_pro_mcp.google_web import Tab

    tab = Tab.__new__(Tab)
    tab.page = FakeMediaPage(final_url="https://evil.example/x")
    with pytest.raises(FlowError, match="redirected"):
        asyncio.run(tab.save_media("https://lh3.google.com/gg-dl/x", tmp_path, "g"))
    assert not list(tmp_path.iterdir())
