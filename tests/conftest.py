import pytest


@pytest.fixture(autouse=True)
def _isolated_config(monkeypatch, tmp_path_factory):
    """Keep the audit log, spending ledger and worktrees out of the real config folder,
    and start every test without allowed-roots or Jules repo settings from the shell."""
    monkeypatch.setenv("GEMINI_PRO_CONFIG_DIR", str(tmp_path_factory.mktemp("config")))
    for name in ("GEMINI_PRO_ALLOWED_ROOTS", "GEMINI_PRO_JULES_REPOS", "GEMINI_PRO_AUTO_APPROVE"):
        monkeypatch.delenv(name, raising=False)
