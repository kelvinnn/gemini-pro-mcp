# gemini-pro-mcp (hardened fork)
<!-- mcp-name: io.github.Muzaqil555/gemini-pro-mcp -->

## Hardened fork

This is a fork of [Muzaqil555/gemini-pro-mcp](https://github.com/Muzaqil555/gemini-pro-mcp) by Muzaqil Hesenli (MIT). Every feature is the upstream author's work and is kept; this fork adds safeguards around what leaves your machine, what can spend money and what can change your files. It is not published to PyPI: install it from a commit of this repository that you have reviewed (see [Install the fork](#install-the-fork)).

### Why this fork exists

A security review of upstream v0.1.8 found no malware, and every host the server talks to belongs to Google. It did find six places where the server could send data, spend money or change files without the user knowing:

1. **Credits spent without asking.** `flow_make_video` answered Flow's cost question itself, ignoring `GEMINI_PRO_AUTO_APPROVE`, although the module said every spend needs approval.
2. **Edits where "read-only" was promised.** `gemini_code` ran the Antigravity CLI in `accept-edits` mode directly in your folder, while `agy.py` said every call runs in read-only plan mode.
3. **No filter on what is sent.** Files named in `paths` went into the prompt, and folders went to `--add-dir`, unchecked, so `.env` files and private keys could reach Google.
4. **Context sent without telling you.** The plugin's skill and commands told the agent to send local files and conversation context to Gemini without asking first.
5. **An open door to the signed-in browser.** The browser tools started Chrome with `--remote-debugging-port` on 127.0.0.1 against a profile signed in to Google, so any program on the machine could drive that Google account while Chrome ran.
6. **Unpinned installs.** The install lines used `uvx gemini-pro-mcp` (whatever PyPI serves that day), and `uvx --from git+...` ignores `uv.lock`, so two installs could run different code and dependencies.

The choice was to keep every feature and add safeguards, rather than remove tools: what the tools do is useful, and the problems were about consent, spending and isolation. So the fork adds checks where data leaves your machine, where money is spent and where files change, plus local records of each, and leaves the rest of the upstream code alone so upstream updates can still be reviewed and merged. The fork is public so the changes can be read and checked by anyone who installs it.

### Safeguards

| Safeguard | What it does | Settings |
|---|---|---|
| Outbound secret filter | Every file embedded in a Gemini prompt, every folder handed to the Antigravity CLI, and every upload (Gemini API, Gemini app, Notebooks, `google_act`) is checked first. Refused, with the file named in the error: `.env*`, `*.pem`, `*.key`, `id_rsa*`, `id_ed25519*`, `credentials*`, `*.p12`, `.npmrc`, `.pypirc`, `.netrc`, and anything your repository's `.gitignore` ignores (`git check-ignore`). The Antigravity session also denies `read_file` on the same name patterns, as a second layer for files inside a folder Gemini is given. | none (always on) |
| Allowed roots | When set, any path or folder outside these folders is refused, after symlinks are resolved. A safe default is the one folder that holds the projects you are willing to share with Google, for example `~/code`; never your whole home folder. | `GEMINI_PRO_ALLOWED_ROOTS` (paths separated like `PATH`, i.e. `:` on macOS/Linux, `;` on Windows); unset = no limit |
| Audit log | One JSON line per send: time, tool, destination service, file paths, sizes and character counts, and spending. Never file contents, prompts or answers. Mode 600. | `~/.config/gemini-pro-mcp/audit.jsonl` (folder: `GEMINI_PRO_CONFIG_DIR`) |
| `gemini_code` isolation | Refuses a folder that is not in a git repository with a clean working tree. Gemini edits a new `git worktree` on a new `gemini-code/...` branch under the config folder and the tool returns the diff. Your checkout and current branch are never touched, and git-ignored files such as `.env` are not in the worktree at all. | `worktree=` continues an earlier task |
| Flow approval | No path spends Flow credits without approval. `flow_generate` stops at Flow's cost question (answer with `flow_approve`). `flow_make_video` first returns its plan and estimate and only starts when called again with `approved_credits`; it stops if Flow's stated prices would exceed that. `google_act` will not click Flow's cost question. | `GEMINI_PRO_AUTO_APPROVE=1` skips the question (caps still apply) |
| Spending caps | Per-call and per-day caps, kept in a local ledger (`spending.json`, mode 600, one total per local day). Flow uses the price Flow states; the paid Gemini API media tools use an estimate made before the call. A call over a cap is refused before anything is spent. | `GEMINI_PRO_FLOW_MAX_CREDITS_PER_CALL` (100), `GEMINI_PRO_FLOW_MAX_CREDITS_PER_DAY` (300), `GEMINI_PRO_MEDIA_MAX_USD_PER_CALL` (2), `GEMINI_PRO_MEDIA_MAX_USD_PER_DAY` (10) |
| Jules limits | Jules always waits for plan approval (`require_plan_approval=False` is refused), and `jules_start` only accepts repositories you list. | `GEMINI_PRO_JULES_REPOS`, e.g. `owner/repo, owner/other` (unset = no repository) |
| Browser without a debugging port | The browser tools no longer start Chrome with `--remote-debugging-port` (which let any local program drive your signed-in Google account). Playwright starts the dedicated profile with `launch_persistent_context` over a pipe; no port is opened. `flow-login` opens plain Chrome with no automation. The profile folder is `chmod 700`, and the browser closes after an idle period. | `GEMINI_PRO_BROWSER_IDLE_SECONDS` (600); `GEMINI_PRO_FLOW_PORT` is gone |
| Browser site limits | Tabs only navigate to the Google AI sites the tools use. Account, payment and data pages (`myaccount`, `pay`, `payments`, `takeout`, `admin`, `passwords.google.com`, and Google One purchase and subscription pages) never load, in any frame. Page text returned to the model is wrapped in an `<untrusted-page-content>` marker the page cannot close early. | none (always on) |
| Ask before sending | The Claude Code plugin's skill, its six commands and the six MCP prompts make the agent list every file, folder and piece of conversation context it will send, where it goes and what it may cost, and wait for your yes. | none |
| Honest annotations | Tools that spend credits or money, and `google_act`, are marked destructive (with a title saying so) so clients that ask before destructive tools ask before these. `gemini_ask` and `gemini_research` say that the prompt and files go to Google. | none |
| Pinned, locked install | The plugin starts this fork at one full commit with dependency versions from `uv.lock` (`plugins/gemini-pro/constraints.txt`); `setup` registers `uv run --locked` from your checkout; the Gemini CLI extension uses `uv run --locked`. Nothing installs the upstream PyPI package, and the PyPI publishing workflow is disabled. | see below |

Put settings in `~/.config/gemini-pro-mcp/.env` (or the client's `env` config), for example:

```
GEMINI_PRO_ALLOWED_ROOTS=~/code
GEMINI_PRO_JULES_REPOS=owner/repo
GEMINI_PRO_FLOW_MAX_CREDITS_PER_DAY=100
GEMINI_PRO_MEDIA_MAX_USD_PER_DAY=5
```

### Ask before spending or editing in Claude Code

The plugin tells the agent to ask, but a permission rule makes Claude Code itself ask, whatever the agent decides. Add `ask` rules to `~/.claude/settings.json` (or a project's `.claude/settings.json`):

```json
{
  "permissions": {
    "ask": [
      "mcp__gemini-pro__flow_*",
      "mcp__gemini-pro__gemini_code",
      "mcp__gemini-pro__jules_start",
      "mcp__gemini-pro__jules_approve_plan",
      "mcp__gemini-pro__video_*",
      "mcp__gemini-pro__image_generate",
      "mcp__gemini-pro__google_act"
    ]
  }
}
```

If your Claude Code version does not accept the `*` inside a tool name, list the tools one by one (`flow_make_video`, `flow_generate`, `flow_approve`, `video_generate`, `video_edit`...). The names above are for a server registered as `gemini-pro` (`setup` or `claude mcp add`). Tools from the plugin's own server have a longer prefix; run `/mcp` in Claude Code to see the exact names. Consider `gemini_ask`, `notebook_create`, `notebook_add_sources` and `gemini_app` too: they send files to Google.

### Install the fork

You need [uv](https://docs.astral.sh/uv/) and git. Use a commit you have reviewed, and check the diff again before you move to a newer one.

```bash
git clone https://github.com/kelvinnn/gemini-pro-mcp
cd gemini-pro-mcp
git checkout <commit>
uv sync --locked --extra flow
uv run --locked gemini-pro-mcp setup --client claude
```

`uv sync --locked` installs exactly the versions and hashes in `uv.lock` and fails if the lock does not match. `setup` registers `uv --directory <this checkout> run --locked gemini-pro-mcp` in the clients you choose (`--client` is repeatable; add `--browser` for the browser tools). To register it by hand:

```bash
claude mcp add gemini-pro --scope user -- uv --directory /path/to/gemini-pro-mcp run --locked gemini-pro-mcp
```

**Claude Code plugin.** The plugin starts the server with `uvx --constraints <plugin>/constraints.txt --from git+https://github.com/kelvinnn/gemini-pro-mcp@<commit> gemini-pro-mcp`. The commit is pinned in `plugins/gemini-pro/.claude-plugin/plugin.json` and is changed by hand when the fork changes; check it before you install or update the plugin. `uvx` cannot use `uv.lock`, so the constraints file pins the same versions without hash checking; the checkout install is the stronger option.

**Browser tools.** From the checkout: `uv run --locked gemini-pro-mcp setup --client claude --browser`, then `uv run --locked --extra flow gemini-pro-mcp flow-login`, sign in to Google in the Chrome window that opens, and quit that Chrome (Cmd+Q on macOS; closing the window is not enough) before using the tools.

### Scan it yourself

SkillSpector (a security scanner for agent skills) is not required, but if you use it, both parts ship a baseline of findings that were checked by hand, each with its reason (`.skillspector-baseline.yaml`). Read the reasons before you trust them:

```bash
skillspector scan plugins/gemini-pro --use-shipped-baseline
skillspector scan src/gemini_pro_mcp --use-shipped-baseline
```

Without the baseline the server scores high because the scanner matches the secret filter's own refuse list (`.env`, `.npmrc`, `.netrc`), the opt-in auto-approve setting and the fixed `git`/`agy`/Chrome commands. With it, the plugin scored 0 and the server 3 (one low note: pages load in English so the tools can find buttons by their labels).

### Risks that remain

- **Google's terms.** The browser tools automate Google's web apps (Flow, the Gemini app, Notebooks, AI Mode). Google may object to that, and may limit or suspend the account. Use a separate Google account for the browser profile if you can.
- **What you send still goes to Google.** The filter works on file names and `.gitignore`, not on contents: a key pasted inside an ordinary tracked file, or into a prompt, is sent. Files inside a folder you hand to Gemini are protected by Antigravity's `read_file` deny rules for the same name patterns (not tested against every agy version), not by the server, and git-ignored files there are not filtered. Data you send is handled under Google's terms for that service.
- **Prompt injection.** Page text is marked untrusted, and Gemini's and Jules' answers can still contain instructions; the model may follow them. Keep the permission rules above.
- **Caps are local estimates.** Flow caps use the price Flow states (or 12 credits when none can be read); media caps use estimates. `google_act` can still press buttons inside Flow tool apps or other Google apps that use plan limits or credits; only Flow's cost question is blocked. Spending made outside this server is not counted.
- **The signed-in browser.** While it runs (until the idle timeout) it is a live Google session, and any program running as you can read the profile folder, as with any browser profile.
- **Auto-approve** (`GEMINI_PRO_AUTO_APPROVE=1`) removes the question to you; only the caps remain.
- **The audit log** is a local file that any program running as you can change; it is a record, not a tamper-proof log.
- **Updates.** Upstream changes are not pulled automatically. Review them before you merge them here or move your pinned commit.

The rest of this README is the upstream documentation, with install commands changed to the fork.


**English** · [Türkçe](docs/README.tr.md) · [Русский](docs/README.ru.md) · [Azərbaycanca](docs/README.az.md)

**Ask Gemini to review your code from Claude Code, Cursor, Antigravity, Gemini CLI, Codex, Claude Desktop or Windsurf.** Use your Google AI Pro subscription for a second opinion, Deep Research, Flow videos and Gemini Notebooks.

[![CI](https://github.com/Muzaqil555/gemini-pro-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/Muzaqil555/gemini-pro-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
[![MCP Registry](https://img.shields.io/badge/MCP%20Registry-listed-8A2BE2)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Muzaqil555/gemini-pro-mcp)
[![Glama score](https://glama.ai/mcp/servers/Muzaqil555/gemini-pro-mcp/badges/score.svg)](https://glama.ai/mcp/servers/Muzaqil555/gemini-pro-mcp)
[![Mentioned in Awesome Gemini CLI](https://awesome.re/mentioned-badge.svg)](https://github.com/Piebald-AI/awesome-gemini-cli)
[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/muzaqil555/gemini-pro-mcp)

### Try it in your coding agent

Send this in the chat of a coding agent that can run commands on your computer:

> Install https://github.com/kelvinnn/gemini-pro-mcp here, from a checkout pinned to commit <commit>, following its INSTALL.md.

The agent should follow [Install the fork](#install-the-fork): a checkout at a commit you reviewed, `uv sync --locked`, then `setup`. In **Claude Code**, the plugin (`claude plugin install gemini-pro --marketplace kelvinnn/gemini-pro-mcp`) adds the Gemini skill and six slash commands; it runs the commit pinned in its manifest (see above). For other clients or to verify an existing installation, follow the [agent installation instructions](INSTALL.md).

### Try your first review

After reloading your agent, start with `google_pro_benefits` to check the connection. It works offline after installation. For a live review, sign in once with `agy` using your Google AI Pro or Ultra account, then paste this into the same chat:

```text
Ask Gemini to review this Python checkout change. Free orders have price 0.
Old: if price is None: raise ValueError("missing price")
New: if not price: raise ValueError("missing price")
Which order breaks? Give me one regression test.
```

**What to look for:** The new condition rejects a free order because zero is false in Python. A regression test should check that a price of zero is accepted. You can try this in an empty project.

[![Claude asks Gemini to review a checkout change. A test reproduces the free-order bug and passes after the fix.](https://raw.githubusercontent.com/Muzaqil555/gemini-pro-mcp/main/docs/checkout-review.gif)](https://github.com/Muzaqil555/gemini-pro-mcp/releases/download/v0.1.7/checkout-review.mp4)

[Watch the 30-second review (MP4)](https://github.com/Muzaqil555/gemini-pro-mcp/releases/download/v0.1.7/checkout-review.mp4) · Edited excerpts from a real Claude Code session.

<details>
<summary>Installation commands for all seven clients</summary>

| Client | Client ID | Installation |
|---|---|---|
| Claude Code | `claude` | Run setup, or install the plugin with `/plugin install gemini-pro --marketplace kelvinnn/gemini-pro-mcp` once its commit is pinned. |
| Gemini CLI | `gemini` | Run setup, or install the extension with `gemini extensions install https://github.com/kelvinnn/gemini-pro-mcp --ref <commit>` (it runs `uv run --locked`). Open a project you trust and confirm folder trust when prompted to enable MCP. |
| Antigravity | `agy` | Run setup, then reload the MCP servers in Antigravity. |
| Cursor | `cursor` | Run setup, then open Cursor Settings → Tools & MCP. |
| Codex | `codex` | Run setup, then start a new session. |
| Claude Desktop | `claude-desktop` | Run setup in a terminal, then quit and reopen Claude Desktop. |
| Windsurf | `windsurf` | Run setup, then refresh the MCP servers. |

To register standalone MCP servers across all detected clients, run `uv run --locked gemini-pro-mcp setup` in your checkout. See the [prerequisites](#1-prerequisites) for optional tools and billing.

</details>

If it saves you an API bill or a tab switch, a ⭐ helps other AI Pro users find it.

## Why use it

- **No extra bill for Gemini.** `gemini_ask`, `gemini_research` and `gemini_code` run on your AI Pro plan's limits through the Antigravity CLI, not on a pay-per-token API key.
- **The whole plan, not just chat.** The tools reach Deep Research, Flow (any-length videos and every Flow tool), Gemini Notebooks (Audio Overviews, quizzes, slides), AI Mode, Jules and the Gemini app. `google_pro_benefits` lists each benefit and the tool that reaches it.
- **A second brain for your coding agent.** Claude or Codex can ask Gemini for a review, a sourced web search or a delegated edit without leaving the session.
- **Set up in one command, checked in one more.** `setup` adds the server to every client it finds. `doctor` checks what works and tells you how to fix what does not.
- **Safe by default.** Gemini reads in a sandbox and cannot change files unless you call `gemini_code`, which only edits a new git worktree. Paid calls ask you first. The browser tools are off until you turn them on, and the server never sees or types your Google password.

Ask your agent things like:

> *"Get a second opinion from Gemini on `src/auth.py`."*
> *"Research what changed in Flutter 3.47, with sources."*
> *"Make a 2 minute video of a fox's journey through a snowy forest with my Flow credits."*
> *"Put these three PDFs in a Gemini Notebook and make an Audio Overview."*
> *"Turn this logo sketch (`./sketch.png`) into a clean flat icon, 2K."*

<p align="center"><img src="https://raw.githubusercontent.com/Muzaqil555/gemini-pro-mcp/main/docs/demo.svg" alt="Demo: doctor checks the setup, Claude asks Gemini for a code review on the AI Pro plan, then reads the Flow credits left" width="900"></p>

<p align="center"><img src="https://raw.githubusercontent.com/Muzaqil555/gemini-pro-mcp/main/docs/demo.gif" alt="Demo: one sentence in Claude Code becomes a 2 minute video of a day in Baku, made in Google Flow on the AI Pro plan's credits" width="720"></p>

## How it compares

Most Gemini MCP servers give your agent one thing: a chat with Gemini, or the Gemini API's media models. This one covers the whole AI Pro plan.

| | **gemini-pro-mcp** | [gemini-mcp-tool](https://github.com/jamubc/gemini-mcp-tool) | [RLabs gemini-mcp](https://github.com/RLabs-Inc/gemini-mcp) | [GuDaStudio geminimcp](https://github.com/GuDaStudio/geminimcp) |
|---|---|---|---|---|
| Gemini on your AI Pro plan, no API key | ✅ Antigravity CLI | ✅ Antigravity CLI (experimental) | ❌ API key | Gemini CLI[^cli] |
| Ask Gemini, review local files | ✅ | ✅ | ✅ | ✅ |
| Deep Research | ✅ | — | ✅ (API) | — |
| Images and video | ✅ (API, and Flow on the plan) | — | ✅ (API) | — |
| Google Flow: any-length videos, every Flow tool | ✅ | — | — | — |
| Gemini Notebooks (Audio Overviews, quizzes...) | ✅ | — | — | — |
| Jules coding agent | ✅ | — | — | — |
| One-command setup for seven MCP clients | ✅ `setup` + `doctor` | Claude Code and Desktop | Claude Code | Claude Code |

Based on each project's README in November 2026. Corrections are welcome in an issue.

[^cli]: Google retired the Gemini CLI for Google AI Pro and Ultra users on 2026-06-18 in favor of the Antigravity CLI. API-key and enterprise users can still use it.

One MCP server, five ways into Google's AI:

| Group | Tools | Runs on | Cost |
|---|---|---|---|
| **Gemini (subscription)** | `gemini_ask`, `gemini_research`, `gemini_code`, `gemini_agents`, `gemini_models` | [Antigravity CLI](https://antigravity.google) signed in with your Google AI Pro/Ultra account | Free: uses your plan's limits |
| **Jules** | `jules_start`, `jules_status`, `jules_approve_plan`, `jules_message`, `jules_sources`, `jules_sessions` | Official Jules API (`JULES_API_KEY`) | Your plan's Jules limits |
| **Media (Gemini API)** | `video_generate`, `video_edit`, `video_check`, `image_generate`, `video_stitch` | Official Gemini API: Omni Flash video, Nano Banana images | Generation is billed per use. Checking a result and stitching local clips are free. |
| **Google AI web apps** *(experimental)* | `gemini_app`, `gemini_app_result`, `google_ai_mode`, `notebook_*`, `google_page`, `google_act`, `google_pro_benefits` | Your own signed-in Chrome: Gemini app, Notebooks, AI Mode, AI Studio, Colab, Flow Music, Docs | Your plan's limits |
| **Flow** *(experimental)* | `flow_make_video`, `flow_job`, `flow_generate`, `flow_approve`, `flow_reject`, `flow_collect`, `flow_status`, `flow_tools`, `flow_open_tool`: **every Flow feature and tool** | Your own signed-in Chrome at flow.google.com | Your plan's monthly Flow credits (e.g. 12 credits for an 8 s video) |

## Quick start

### 1. Prerequisites

- [uv](https://docs.astral.sh/uv/) and git, and a checkout of this fork at a commit you reviewed, synced with `uv sync --locked --extra flow` (see [Install the fork](#install-the-fork)). Run the commands below in that checkout.
- For the **Gemini tools**: install the [Antigravity CLI](https://antigravity.google), run `agy` once and sign in with your Google AI Pro/Ultra account.
- For the **media tools**: an API key from [Google AI Studio](https://aistudio.google.com/apikey) with billing enabled. See [Costs](#costs).

### 2. Add it to your clients (one command)

```bash
uv run --locked gemini-pro-mcp setup
```

`setup` finds Claude Code, Codex, the Antigravity CLI, the Gemini CLI, Cursor, Claude Desktop and Windsurf on your computer, adds the server to each one, and then checks what works: the Antigravity sign-in, your API keys, Chrome and the Flow profile. Each item it reports as missing comes with the fix. Restart the clients afterwards.

- `--browser` also enables the Flow, Gemini app, AI Mode and Notebook tools. Run `uv run --locked --extra flow gemini-pro-mcp flow-login` once afterwards, sign in to Google in the window that opens, and close it.
- `--auto-approve` pre-approves spending, so paid tools run without asking first (the spending caps still apply).
- `--client codex` (repeatable: `claude`, `codex`, `agy`, `gemini`, `cursor`, `claude-desktop`, `windsurf`) sets up only the clients you name. `--dry-run` shows the changes without making them.
- Optional: `uv run --locked gemini-pro-mcp auth` interactively saves `JULES_API_KEY` (Jules) or `GEMINI_API_KEY` (paid API media) to `~/.config/gemini-pro-mcp/.env` with hidden input. Core Gemini, Deep Research, Flow and Notebook tools run on your Google AI Pro plan and need **no API key**.

Edited config files are backed up next to themselves (`config.toml.bak`, `settings.json.bak`). To check things again later, without changing anything:

```bash
uv run --locked --extra flow gemini-pro-mcp doctor --flow
```

To add the server by hand instead, use the client's own command:

**Claude Code**

```bash
claude mcp add gemini-pro --scope user -- uv --directory /path/to/gemini-pro-mcp run --locked gemini-pro-mcp
```

**Codex**

```bash
codex mcp add gemini-pro -- uv --directory /path/to/gemini-pro-mcp run --locked gemini-pro-mcp
```

Or in `~/.codex/config.toml`. Raise the tool timeout: Flow and Deep Research calls take minutes, longer than Codex's default.

```toml
[mcp_servers.gemini-pro]
command = "uv"
args = ["--directory", "/path/to/gemini-pro-mcp", "run", "--locked", "gemini-pro-mcp"]
startup_timeout_sec = 60
tool_timeout_sec = 900
```

**Antigravity CLI and Gemini CLI**

```bash
agy mcp add gemini-pro -- uv --directory /path/to/gemini-pro-mcp run --locked gemini-pro-mcp
gemini mcp add gemini-pro uv --directory /path/to/gemini-pro-mcp run --locked gemini-pro-mcp
```

Settings go in as environment variables, e.g. `agy mcp add --env GEMINI_PRO_ENABLE_BROWSER=1 gemini-pro -- ...`, or in the `.env` file below.

**As a Gemini CLI extension or a Claude Code plugin.** Both add the server without the browser tools; for those, run `setup --browser` as above. Run `uv run --locked gemini-pro-mcp doctor` in your checkout afterwards to see what works. The Claude Code plugin also adds six commands: `/gemini-pro:gemini-review` (Gemini reviews your diff, then Claude checks each point), `/gemini-pro:gemini-research`, `/gemini-pro:second-opinion`, `/gemini-pro:jules`, `/gemini-pro:notebook` and `/gemini-pro:video`. It also adds a skill that picks the right tool for each request. Every MCP client also gets the same six workflows directly as MCP prompts (`gemini_review`, `gemini_research`, `second_opinion`, `jules_task`, `notebook_workflow`, `make_video`).

```bash
gemini extensions install https://github.com/kelvinnn/gemini-pro-mcp --ref <commit>
```

In Claude Code (after a pushed commit is pinned in the plugin manifest):

```
/plugin install gemini-pro --marketplace kelvinnn/gemini-pro-mcp
```

**Claude Desktop, Cursor, Windsurf and other clients.** Add this to the client's MCP config:

```json
{
  "mcpServers": {
    "gemini-pro": {
      "command": "uv",
      "args": ["--directory", "/path/to/gemini-pro-mcp", "run", "--locked", "gemini-pro-mcp"]
    }
  }
}
```

### 3. Add your API key (media tools only)

Put it in `~/.config/gemini-pro-mcp/.env` so it stays out of client configs:

```
GEMINI_API_KEY=your-key
```

Or pass it as an `env` entry in the client config. Restart the client afterwards.

## Tools

### Gemini on your subscription

| Tool | What it does |
|---|---|
| `gemini_ask` | Ask Gemini anything. Pass `paths` with local files, and the server sends their text with the prompt (up to 20 000 characters per file). Pass `conversation_id` to continue a chat. |
| `gemini_research` | Live web research with Google Search. The answer ends with source URLs. |
| `gemini_models` | Lists the models your account can use, for example Gemini 4 Argon and Gemini 3.8 Flash. |

`gemini_ask` and `gemini_research` run `agy --print` in **plan mode with the sandbox on**, so Gemini can read and search but cannot change your files or run commands. `gemini_code` runs in accept-edits mode, but only in a new git worktree of a clean repository (see [Hardened fork](#hardened-fork)). MCP tools and terminal commands from your own agy config are denied for every run: they could act outside your computer, and headless agy can't ask you about them.

**Known limitation, Antigravity CLI 1.5.** Run headless, agy can't get approval to read or write files, and in tests it ignored allow rules for them. `gemini_ask` works around this by sending the files' text with the prompt. `gemini_code` can't: it stops after about half a minute with agy's explanation, and changes nothing. Until agy fixes this, use Jules (`jules_start`) for code changes.

### Media through the Gemini API

| Tool | What it does |
|---|---|
| `video_generate` | Text to video with native audio. Optional first frame, last frame and up to 3 reference images. 16:9 or 9:16, 360p to 4K. |
| `video_edit` | Edit a previous result (`previous_id`) or a local clip of 10 s or less, or extend it, up to 40 s in total. |
| `video_check` | Fetches a video that was still rendering. Free. |
| `image_generate` | Create or edit images with Nano Banana 2.1, Nano Banana 2 Lite or Nano Banana Pro, at 1K, 2K or 4K. |
| `video_stitch` | Joins clips into one MP4, locally and for free (bundled ffmpeg, `flow` extra). |

Files are saved to `~/gemini-pro-output` (change it with `GEMINI_PRO_OUTPUT_DIR`).

> Video uses **Gemini Omni Flash**. Google shut down the Veo 3.1 preview models on 2026-10-22 and recommends Omni Flash instead.

## Costs

Prices are taken from [Google's pricing page](https://ai.google.dev/gemini-api/docs/pricing) as of October 2026. Check it for current numbers.

| What | Price | Free tier |
|---|---|---|
| Gemini tools (`gemini_*`) | Included in Google AI Pro/Ultra (plan limits apply) | n/a |
| Video, Omni Flash 720p | about $0.10 per second (8 s ≈ $0.80) | none |
| Image, Nano Banana 2.1 | $0.034 (1K) / $0.05 (2K) / $0.11 (4K) | none |
| Image, Nano Banana Pro | $0.13 (1K/2K) / $0.24 (4K) | none |

**Does Google AI Pro pay for the API?** Not directly. Google says plan benefits apply in the AI Studio web UI, and API-key usage is billed separately. AI Pro does include a monthly Google Cloud credit through the Google Developer Program, which can be spent on the Gemini API once billing is enabled. Google's blog gives the amount as $10/month.

By default the server tells the model to **confirm with you before every paid call**. If you would rather not be asked, set `GEMINI_PRO_AUTO_APPROVE=1`: the model then just does it and reports the cost afterwards. In this fork the per-call and per-day spending caps apply either way (see [Hardened fork](#hardened-fork)).

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | (none) | Gemini API key for the media tools |
| `JULES_API_KEY` | (none) | Jules API key from jules.google.com/settings, for the `jules_*` tools |
| `GEMINI_PRO_OUTPUT_DIR` | `~/gemini-pro-output` | Where videos and images are saved |
| `AGY_PATH` | `agy` on PATH | Path to the Antigravity CLI |
| `GEMINI_PRO_AGY_MODEL` | agy's default | Default model for `gemini_*` tools |
| `GEMINI_PRO_AGY_TIMEOUT` | `600` | Seconds per Antigravity request |
| `GEMINI_PRO_ENABLE_BROWSER` | off | `1` registers the browser tools (Flow, Gemini app, AI Mode, Google AI sites) |
| `GEMINI_PRO_FLOW_PROJECT` | open or most recent project | Flow project id to work in |
| `GEMINI_PRO_AUTO_APPROVE` | off | `1` = spending is pre-approved: no confirmation questions, Flow requests are approved automatically (within the caps) |
| `GEMINI_PRO_ALLOWED_ROOTS` | (no limit) | Only paths inside these folders may be sent or edited (`:`-separated; `;` on Windows) |
| `GEMINI_PRO_JULES_REPOS` | (none) | Repositories `jules_start` may use, e.g. `owner/repo, owner/other` |
| `GEMINI_PRO_FLOW_MAX_CREDITS_PER_CALL` | `100` | Most Flow credits one call (or one `flow_make_video` job) may spend |
| `GEMINI_PRO_FLOW_MAX_CREDITS_PER_DAY` | `300` | Most Flow credits per local day, across all tools |
| `GEMINI_PRO_MEDIA_MAX_USD_PER_CALL` | `2` | Most estimated US dollars per paid media call |
| `GEMINI_PRO_MEDIA_MAX_USD_PER_DAY` | `10` | Most estimated US dollars per local day for the paid media tools |
| `GEMINI_PRO_BROWSER_IDLE_SECONDS` | `600` | Close the automated browser after this long without a browser tool call |
| `GEMINI_PRO_CONFIG_DIR` | `~/.config/gemini-pro-mcp` | Audit log, spending ledger and `gemini_code` worktrees |
| `GEMINI_PRO_ENV_FILE` | `~/.config/gemini-pro-mcp/.env` | Optional file with any of the above |

## Everything in Google AI Pro

`google_pro_benefits` lists every benefit of the plan and the tool that reaches it. Here is the short version:

| Benefit | How this server reaches it |
|---|---|
| Gemini app: Helium or 4 Hydrogen, Neon, Carbon, thinking levels, files | `gemini_app` |
| Deep Research | `gemini_app(tool="deep_research")`, then `gemini_app_result` |
| Images (Nano Banana), Veo videos, music, Canvas, Guided learning in Gemini | `gemini_app(tool=...)` |
| Gemini Notebook (former NotebookLM): sources, Audio/Video Overviews, slides, quizzes... | `notebook_list`, `notebook_create`, `notebook_add_sources`, `notebook_ask`, `notebook_studio` |
| AI Mode in Google Search | `google_ai_mode` |
| Google Flow: video, images, every Flow tool | `flow_*` tools |
| Antigravity: Gemini 4 Argon on your quota | `gemini_ask`, `gemini_research`, `gemini_code` (edits a new git worktree), `gemini_agents` |
| Jules coding agent (GitHub, PRs) | `jules_start`, `jules_status`, `jules_approve_plan`, `jules_message`, `jules_sources`, `jules_sessions` (official API, `JULES_API_KEY`) |
| AI Studio, Colab, Flow Music, Gemini in Docs | `google_page` / `google_act` |
| $10/month Cloud credit (Developer Program) | `video_generate`, `image_generate` (Gemini API) |
| 5 TB storage, Gmail, Calendar | Google's official MCP connectors |
| Mobile-only or US-only features (Photos AI, Auto browse, TV Create Hub, Earth...) | Listed by `google_pro_benefits` as out of reach |
| Buying AI credits | Never automated |

`google_page` and `google_act` work like a person in your browser. They read a page as numbered elements, then click, type, upload files, choose options and download results, so a new feature in any of these apps is usable on day one. They only operate the Google AI sites listed in `sites.py`. Sign-in pages are never operated, and payment and account pages never load.

## Flow (experimental)

[Google Flow](https://flow.google.com) has no public API. The Flow tools drive the website in a **dedicated Chrome profile that you sign in to yourself**:

```bash
uv run --locked --extra flow gemini-pro-mcp flow-login
```

Sign in, quit that Chrome (Cmd+Q on macOS), then set `GEMINI_PRO_ENABLE_BROWSER=1` (the older `GEMINI_PRO_ENABLE_FLOW=1` still works). This enables every browser-based tool: Flow, the Gemini app, AI Mode and the other Google AI sites, all in that one signed-in profile.

| Tool | What it does | Credits |
|---|---|---|
| `flow_make_video` | **Any length** (e.g. `duration_seconds=120`). Gemini splits the idea into 4–8 s shots with matching descriptions, Flow generates each one, and the clips are joined into one MP4. The first call returns the plan and estimate; called again with `approved_credits`, it runs in the background. | ~12 per 8 s |
| `flow_job` | Progress of `flow_make_video`: clips done, credits used, final file | none |
| `flow_generate` | Sends your request to Flow's agent and returns its answer, including the cost question (*"…1 video generation, costing 12 credits?"*) | none |
| `flow_approve` | Answers that question with Approve, waits for the result and saves it (720p MP4 / original image) | **spends credits** |
| `flow_reject` | Declines the pending request | none |
| `flow_collect` | Downloads the newest items of the project | none |
| `flow_status` | Checks the sign-in and shows the credits left | none |
| `flow_tools` | Lists every Flow tool: Google's (Image Editor, Mockup, Shot Explorer, Mask Magic, Video Resizer, Transition Machine, Type Overlays, Shader Effects, Poster Designer…), the community's and your own | none |
| `flow_open_tool` | Opens a tool by name and shows its interface (a Google or community tool becomes your own "Remix of …" copy, as in Flow) | none |
| `google_page` / `google_act` | Read any Flow page or tool as numbered elements, then click, type, upload files, pick options or export, like a person. This reaches whatever has no dedicated tool: Characters, Scenes, Library, upscaling, each tool's controls | depends on the button |

**Every Flow feature is reachable.** Flow's agent (`flow_generate`) handles anything you can ask in words, and `google_page` + `google_act` operate anything with buttons. For example, *"put my last clip through Video Resizer at 9:16"* opens the tool, imports the clip, exports a 9:16 copy and downloads it. That flow was tested end to end.

By default spending is a **separate call**: `flow_generate` stops at Flow's own permission question, and the model has to ask you before it calls `flow_approve`; `flow_make_video` returns its estimate and starts only when called again with `approved_credits`. With `GEMINI_PRO_AUTO_APPROVE=1` the tools approve it themselves. Every approval goes through the spending caps. Either way, keep Flow's *"Confirm before generating: Always"* setting on (the default), because the tools rely on that question.

Tested on 2026-10-21 with Omni 1.1 Flash: an 8 s, 1280×720, 24 fps video for 12 credits, end to end.

> **Read this first.** Automating Flow's website may conflict with Google's terms of service, and it breaks whenever Google changes the page. This project never types or stores your credentials and uses no stealth tricks. If Google shows a CAPTCHA, you solve it. Use at your own risk.

## How it works

```
Claude ── MCP (stdio) ──> gemini-pro-mcp ──┬── agy --print (plan + sandbox) ──> Gemini on your AI Pro plan
                                           ├── google-genai Interactions API ──> Omni Flash / Nano Banana
                                           └── Playwright over a pipe (no port) ──> dedicated Chrome profile ──> Google AI sites only
```

## Roadmap

- [x] Flow: generate, approve and download videos with plan credits
- [x] Flow: videos of any length (`flow_make_video`)
- [ ] Flow: images, characters, smoother shot transitions (extend instead of separate clips)
- [ ] Music generation (Lyria)
- [ ] Publish to PyPI (`uvx gemini-pro-mcp`)
- [ ] Deep Research reports
- [x] Animated demo (`docs/demo.svg`, built by `docs/make_demo.py` from real output)
- [x] Video demo (`docs/demo.gif`, clips from a real `flow_make_video` run)
- [x] One-command setup for Claude Code, Codex, Antigravity CLI and Gemini CLI

Ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Privacy and data

- The server runs on your computer. It has no telemetry and sends nothing to the author.
- Every send is recorded (paths and sizes, never contents) in `~/.config/gemini-pro-mcp/audit.jsonl`, and likely secrets and git-ignored files are refused (see [Hardened fork](#hardened-fork)).
- Your prompts, and the files you ask a tool to read or upload, go to the Google service behind that tool: Gemini through the Antigravity CLI, the Jules API, the Gemini API, or the Google web app open in your own Chrome.
- API keys are read from your environment or from `~/.config/gemini-pro-mcp/.env` and are sent only to the Google API they belong to.
- The server never sees or types your Google password.
- Generated files are saved locally.

The full statement is in the [privacy policy](PRIVACY.md).

## Disclaimer

This is an independent open-source project. It is not affiliated with, endorsed by or sponsored by Google or Anthropic. Gemini, Google AI Pro, Flow and Antigravity are trademarks of Google LLC.

## License

[MIT](LICENSE). Copyright (c) the upstream author (see [LICENSE](LICENSE)); this fork's changes are under the same license.
