from gemini_pro_mcp.flow import page as page_lib


class FakeKeyboard:
    def __init__(self):
        self.pressed = []
        self.typed = []

    async def press(self, key):
        self.pressed.append(key)

    async def type(self, text, delay=0):
        self.typed.append(text)


class FakeTarget:
    first = property(lambda self: self)
    in_permission_question = False

    async def count(self):
        return 1

    async def get_attribute(self, name):
        return None

    async def evaluate(self, script):
        if "flow-permission-message" in script:
            return self.in_permission_question
        return True  # a contenteditable prompt box

    async def click(self, timeout=None):
        pass


class FakeFrame:
    def locator(self, selector):
        return FakeTarget()


class FakePage:
    url = "https://flow.google.com/project/1"

    def __init__(self):
        self.keyboard = FakeKeyboard()
        self.main_frame = FakeFrame()
        self.frames = [self.main_frame]

    async def wait_for_timeout(self, ms):
        pass


async def test_replace_selects_all_with_the_key_of_the_platform():
    # Control+A only moves the cursor on macOS, so the text was added, not replaced.
    page = FakePage()
    await page_lib._act(page, "3", "replace", "new prompt", None)
    assert page.keyboard.pressed == ["ControlOrMeta+A", "Delete"]
    assert page.keyboard.typed == ["new prompt"]


async def test_google_act_does_not_answer_flows_spending_question(monkeypatch):
    monkeypatch.setattr(FakeTarget, "in_permission_question", True)
    import pytest

    with pytest.raises(ValueError, match="flow_approve"):
        await page_lib._act(FakePage(), "7", "click", None, None)


async def test_type_text_keeps_line_breaks_without_sending():
    class Page:
        keyboard = FakeKeyboard()

    page = Page()
    await page_lib.type_text(page, "First paragraph.\n\nSecond paragraph.\r\nThird")
    assert page.keyboard.typed == ["First paragraph.", "Second paragraph.", "Third"]
    assert page.keyboard.pressed == ["Shift+Enter"] * 3
    assert "Enter" not in page.keyboard.pressed


async def test_type_text_types_a_single_line_as_before():
    class Page:
        keyboard = FakeKeyboard()

    page = Page()
    await page_lib.type_text(page, "One line")
    assert page.keyboard.typed == ["One line"] and page.keyboard.pressed == []
