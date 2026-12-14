# Install the hardened fork of gemini-pro-mcp from its repository link

This is the hardened fork of [Muzaqil555/gemini-pro-mcp](https://github.com/Muzaqil555/gemini-pro-mcp). It is not on PyPI: never install the `gemini-pro-mcp` package from PyPI or with plain `uvx gemini-pro-mcp`, which would run the upstream package without this fork's safeguards.

When a user shares this repository link and asks you to install or connect it, install it from a git checkout at one commit, with locked dependencies. The server runs locally over stdio. Check that `uv --version` and `git --version` work. If needed, install uv for the current user ([official uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/)).

## Install

1. Ask the user which commit to install (the one they reviewed), unless they already named it. Do not pick the newest commit on your own.
2. Clone and pin it:

   ```bash
   git clone https://github.com/kelvinnn/gemini-pro-mcp
   cd gemini-pro-mcp
   git checkout <commit>
   uv sync --locked --extra flow
   ```

   `uv sync --locked` installs exactly the versions and hashes in `uv.lock`, and fails if the lock does not match.
3. Register the server in the client, from that checkout:

| Host | Command |
|---|---|
| Claude Code | `uv run --locked gemini-pro-mcp setup --client claude` |
| Gemini CLI | `uv run --locked gemini-pro-mcp setup --client gemini` |
| Antigravity | `uv run --locked gemini-pro-mcp setup --client agy` |
| Cursor | `uv run --locked gemini-pro-mcp setup --client cursor` |
| Codex | `uv run --locked gemini-pro-mcp setup --client codex` |
| Claude Desktop | `uv run --locked gemini-pro-mcp setup --client claude-desktop` |
| Windsurf | `uv run --locked gemini-pro-mcp setup --client windsurf` |

`setup` registers `uv --directory <checkout> run --locked gemini-pro-mcp`. For another host with local stdio support, register that command with its native MCP configuration. Add `--browser` to `setup` only if the user asks for the browser tools (Flow, Gemini app, Notebooks); they then run `uv run --locked --extra flow gemini-pro-mcp flow-login` and sign in to Google themselves.

The Claude Code plugin (`claude plugin install gemini-pro --marketplace kelvinnn/gemini-pro-mcp`) adds the skill and six commands. Use it only once `plugins/gemini-pro/.claude-plugin/plugin.json` pins a full commit (not the `PIN_TO_A_PUSHED_COMMIT` placeholder).

4. Point the user to the "Hardened fork" section of the README: the settings (`GEMINI_PRO_ALLOWED_ROOTS`, `GEMINI_PRO_JULES_REPOS`, the spending caps) and the suggested Claude Code `permissions.ask` rules. Do not change their settings without asking.

## Verify the connection

Reload MCP through the host if it supports that operation. Once the tool is available, call `google_pro_benefits` with `{}`. It works without Google sign-in or API keys. If a new session or a permission prompt is required, tell the user the one action to take and report which check has actually passed. Gemini CLI also requires a trusted project folder.

For a live Gemini code review, the user signs in once with the Antigravity CLI (`agy`). Run `uv run --locked gemini-pro-mcp doctor` in the checkout to see what works.
