"""Gemini through the Antigravity CLI (`agy`), on the user's Google AI Pro quota.

`agy -p` is Google's official non-interactive mode. Every request runs with the
terminal sandbox on and with MCP tools and terminal commands denied.

- gemini_ask, gemini_research and the Flow shot planner run in plan mode: Gemini
  can read what it is given and search the web, but cannot change files.
- gemini_code runs in accept-edits mode, so Gemini CAN edit files, but only in a
  new git worktree on a new branch (see worktree.py), never in the user's checkout.

Everything passed in `paths` is checked by guard.py first, and each run is
recorded in the audit log (audit.py).
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

from . import audit, guard
from . import worktree as worktree_mod
from .config import Settings

# Windows limits a command line to 32 767 characters; keep room for the rest.
MAX_PROMPT_CHARS = 24_000

# After agy prints its answer, it can keep running for minutes while it shuts down,
# because it stops every MCP server in the user's agy config. Once the answer is in,
# run_agy gives agy this long to exit, then stops it.
EXIT_GRACE_SECONDS = 10.0

# Settings for these agy runs only. agy asks before it runs an MCP tool or a terminal
# command, and in print mode it can't ask: it denies the tool and ends the whole turn
# with no answer. Gemini reaches for both often. During web research, for example, it
# tries a search server from the user's agy config or a `curl`. A deny rule instead
# tells Gemini the tool is off, and it carries on with agy's built-in tools. MCP
# servers can also act outside the machine (send mail, spend credits), so denying them
# keeps the read-only tools read-only. The read_file rules are a second layer behind
# guard.check_file: they keep Gemini from opening likely secrets inside a folder it was
# given, which the server itself does not read.
SECRET_READ_DENY = [f"read_file(**/{pattern})" for pattern in guard.SECRET_PATTERNS]
SESSION_SETTINGS = json.dumps(
    {"permissions": {"deny": ["mcp(*)", "command(*)", *SECRET_READ_DENY]}}
)

DESTINATION = "Gemini (Google) via the Antigravity CLI"

# agy's print mode also can't get approval to read a file. An allow rule should cover
# that, but in tests with agy 1.5.14, reads under a matching read_file(...) allow rule
# were still denied (see also google-antigravity/antigravity-cli#565). So the text of
# small files passed in `paths` goes into the prompt itself, and Gemini doesn't need to
# open them. Larger files are only listed by path.
EMBED_FILE_MAX_CHARS = 20_000

Effort = Literal["low", "medium", "high", "xhigh", "max"]

INSTALL_HINT = (
    "The Antigravity CLI (agy) was not found. Install it from "
    "https://antigravity.google, sign in with your Google AI Pro account by "
    "running `agy` once, or set AGY_PATH to the executable."
)

RESEARCH_PROMPT = """Research the question below using web search.
- Use your built-in web search and page-reading tools.
- Prefer primary and official sources; cross-check key facts in more than one source.
- Say plainly when sources disagree or when something could not be verified.
- End with a "Sources" list of the URLs you used.

Question: {question}"""


class AgyError(RuntimeError):
    pass


@dataclass
class AgyResult:
    response: str
    conversation_id: str | None = None
    status: str = ""
    duration_seconds: float | None = None
    usage: dict = field(default_factory=dict)
    finished_reason: str = ""
    notice: str = ""  # what agy wrote to stderr, kept when the answer is empty


def build_args(
    agy: str,
    prompt: str,
    *,
    model: str | None = None,
    conversation_id: str | None = None,
    add_dirs: list[Path] | None = None,
    effort: str | None = None,
    timeout: int = 600,
    mode: str = "plan",
    agent: str | None = None,
) -> list[str]:
    args = [
        agy,
        "--print",
        prompt,
        "--output-format",
        "json",
        "--mode",
        mode,
        "--sandbox",
        "--print-timeout",
        f"{timeout}s",
        "--settings",
        SESSION_SETTINGS,
    ]
    if model:
        args += ["--model", model]
    if conversation_id:
        args += ["--conversation", conversation_id]
    if effort:
        args += ["--effort", effort]
    if agent:
        args += ["--agent", agent]
    for directory in add_dirs or []:
        args += ["--add-dir", str(directory)]
    return args


def last_json_object(text: str) -> dict | None:
    """The JSON object that agy's output ends with, or None if it doesn't end with one."""
    text = text.strip()
    start = text.rfind("\n{")
    candidates = [text] if start == -1 else [text, text[start + 1 :]]
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    return None


def parse_output(stdout: str) -> AgyResult:
    """Reads agy's JSON result (the last JSON object it printed)."""
    data = last_json_object(stdout)
    if data is None:
        text = stdout.strip()
        raise AgyError(f"Unexpected output from agy: {text[:500] or '(empty)'}")
    result = AgyResult(
        response=str(data.get("response") or "").strip(),
        conversation_id=data.get("conversation_id"),
        status=str(data.get("status") or ""),
        duration_seconds=data.get("duration_seconds"),
        usage=data.get("usage") or {},
        finished_reason=str(data.get("finished_reason") or ""),
    )
    if result.status and result.status.upper() != "SUCCESS":
        raise AgyError(f"agy finished with status {result.status}: {result.response[:500]}")
    return result


def read_text_file(path: Path, max_chars: int = EMBED_FILE_MAX_CHARS) -> str | None:
    """The file's text, or None if it is binary, longer than max_chars or can't be read.

    Reads at most 4 bytes per character (the most UTF-8 needs), so a large file
    such as a video passed in `paths` is never loaded into memory.
    """
    limit = 4 * max_chars
    try:
        with path.open("rb") as f:
            data = f.read(limit + 1)
    except OSError:
        return None
    if len(data) > limit or b"\x00" in data[:8192]:
        return None
    text = data.decode("utf-8", errors="replace")
    return text if len(text) <= max_chars else None


def with_files(prompt: str, files: list[Path], sent: list[dict] | None = None) -> str:
    """Puts the text of small files into the prompt, and lists the rest by path.

    The total stays under MAX_PROMPT_CHARS, so the command line fits on Windows.
    Every file must have passed guard.check_file. `sent`, if given, receives one
    audit entry per file (path and characters embedded, never the text).
    """
    budget = MAX_PROMPT_CHARS - len(prompt) - 2_000
    included: list[str] = []
    listed: list[Path] = []
    for path in files:
        text = read_text_file(path)
        block = f'<file path="{path}">\n{text}\n</file>' if text is not None else ""
        if text is not None and len(block) <= budget:
            included.append(block)
            budget -= len(block)
            if sent is not None:
                sent.append(audit.file_entry(path, len(text)))
        else:
            listed.append(path)
            if sent is not None:
                sent.append(audit.file_entry(path, 0))
    parts = []
    if included:
        parts.append(
            "The full text of these files is included below; you don't need to open them.\n\n"
            + "\n\n".join(included)
        )
    if listed:
        parts.append("Files to use:\n" + "\n".join(f"- {path}" for path in listed))
    return "\n\n".join([*parts, prompt])


def workspace_for(paths: list[str] | None) -> tuple[Path, list[Path], list[Path]]:
    """Returns (working dir, dirs to add, files mentioned) for the given paths.

    Each path passes the outbound guard first (secret names, .gitignore, allowed
    roots); a refused path raises guard.OutboundRefused naming it.
    """
    files: list[Path] = []
    dirs: list[Path] = []
    for raw in paths or []:
        resolved = Path(raw).expanduser().resolve()
        if not resolved.exists():
            raise AgyError(f"Path not found: {resolved}")
        path = guard.check_file(raw)
        if path.is_file():
            files.append(path)
            if path.parent not in dirs:
                # agy gets the file's folder as its workspace: check it like a folder.
                dirs.append(guard.check_folder(path.parent))
        elif path.is_dir():
            if path not in dirs:
                dirs.append(path)
        else:
            raise AgyError(f"Path not found: {path}")
    if dirs:
        return dirs[0], dirs[1:], files
    scratch = Path(tempfile.gettempdir()) / "gemini-pro-mcp"
    scratch.mkdir(parents=True, exist_ok=True)
    return scratch, [], files


async def stop_process_tree(process: asyncio.subprocess.Process) -> None:
    """Stops agy together with the processes it started, such as its MCP servers."""
    if process.returncode is not None:
        return
    if sys.platform == "win32":
        try:
            killer = await asyncio.create_subprocess_exec(
                "taskkill",
                "/PID",
                str(process.pid),
                "/T",
                "/F",
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(killer.wait(), 15)
        except (OSError, asyncio.TimeoutError):
            pass
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)  # its own group: see run_agy
        except OSError:
            pass
    try:
        process.kill()  # in case the tree kill missed it
    except OSError:
        pass
    try:
        await asyncio.wait_for(process.wait(), 15)
    except asyncio.TimeoutError:
        pass


async def run_agy(args: list[str], cwd: Path, timeout: int) -> str:
    """Runs agy and returns what it printed to stdout (see run_agy_capture)."""
    out, _err = await run_agy_capture(args, cwd, timeout)
    return out


async def run_agy_capture(args: list[str], cwd: Path, timeout: int) -> tuple[str, str]:
    """Runs agy and returns what it printed to stdout and to stderr.

    Returns as soon as agy has printed a complete JSON result, after giving it
    EXIT_GRACE_SECONDS to exit by itself, rather than waiting for a slow shutdown.
    """
    process = await asyncio.create_subprocess_exec(
        *args,
        cwd=str(cwd),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=sys.platform != "win32",  # lets stop_process_tree reach its children
    )
    stderr_task = asyncio.ensure_future(process.stderr.read())
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout + 30
    out = bytearray()
    try:
        while True:
            chunk = await asyncio.wait_for(
                process.stdout.read(65536), max(deadline - loop.time(), 0.1)
            )
            if not chunk:
                await asyncio.wait_for(process.wait(), max(deadline - loop.time(), 0.1))
                break
            out += chunk
            if last_json_object(out.decode("utf-8", errors="replace")) is not None:
                try:
                    await asyncio.wait_for(process.wait(), EXIT_GRACE_SECONDS)
                except asyncio.TimeoutError:
                    await stop_process_tree(process)
                break
    except asyncio.TimeoutError:
        await stop_process_tree(process)
        stderr_task.cancel()
        raise AgyError(f"agy did not answer within {timeout} s.") from None
    except asyncio.CancelledError:  # the client cancelled the tool call
        await stop_process_tree(process)
        stderr_task.cancel()
        raise
    try:
        err_bytes = await asyncio.wait_for(stderr_task, 5)
    except asyncio.TimeoutError:
        stderr_task.cancel()
        err_bytes = b""
    text = out.decode("utf-8", errors="replace")
    err = err_bytes.decode("utf-8", errors="replace").strip()
    if process.returncode != 0 and not text.strip():
        raise AgyError(f"agy exited with code {process.returncode}: {err[:800]}")
    return text, err


async def ask(
    settings: Settings,
    prompt: str,
    *,
    model: str | None = None,
    conversation_id: str | None = None,
    paths: list[str] | None = None,
    effort: str | None = None,
    mode: str = "plan",
    agent: str | None = None,
    cwd: Path | None = None,
    tool: str = "gemini_ask",
) -> AgyResult:
    if not settings.agy_path:
        raise AgyError(INSTALL_HINT)
    try:
        workdir, extra_dirs, files = workspace_for(paths)
    except guard.OutboundRefused as e:
        raise AgyError(str(e)) from None
    cwd = cwd or workdir
    sent: list[dict] = []
    if files:
        prompt = with_files(prompt, files, sent)
    if len(prompt) > MAX_PROMPT_CHARS:
        raise AgyError(
            f"Prompt is {len(prompt)} characters (limit {MAX_PROMPT_CHARS}), with the "
            "text of any files in `paths`. Split the work into smaller requests."
        )
    args = build_args(
        settings.agy_path,
        prompt,
        model=model or settings.agy_model,
        conversation_id=conversation_id,
        add_dirs=extra_dirs,
        effort=effort,
        timeout=settings.agy_timeout,
        mode=mode,
        agent=agent,
    )
    audit.record(
        tool,
        DESTINATION,
        files=sent or None,
        prompt_chars=len(prompt),
        folders=[str(d) for d in [cwd, *extra_dirs]],
    )
    out, err = await run_agy_capture(args, cwd, settings.agy_timeout)
    result = parse_output(out)
    if not result.response and err:
        result.notice = err[-500:]
    return result


def format_result(result: AgyResult) -> str:
    footer = []
    if result.conversation_id:
        footer.append(f"conversation_id: {result.conversation_id} (pass it to continue)")
    if result.duration_seconds is not None:
        footer.append(f"took {result.duration_seconds:.0f} s")
    body = result.response
    if not body:
        reason = f" (finished_reason: {result.finished_reason})" if result.finished_reason else ""
        body = (
            f"Gemini returned no text{reason}. Ask again, passing the conversation_id "
            "below, or rephrase the request. After gemini_code, check the diff below: "
            "Gemini may have changed files anyway."
        )
        if result.notice:
            body += f"\nagy said: {result.notice}"
    return body + ("\n\n---\n" + " · ".join(footer) if footer else "")


def parse_models(stdout: str) -> list[tuple[str, str]]:
    models = []
    for line in stdout.splitlines():
        if "\t" in line:
            model_id, name = line.split("\t", 1)
            models.append((model_id.strip(), name.strip()))
    return models


# Read-only for the user's machine; the prompt and any files in `paths` go to Google.
READ_ONLY = ToolAnnotations(
    title="Sends the prompt and listed files to Gemini (Google)",
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=False,
    openWorldHint=True,
)


def register(mcp: MCPServer, settings: Settings) -> None:
    @mcp.tool(annotations=READ_ONLY)
    async def gemini_ask(
        prompt: str,
        model: str | None = None,
        paths: list[str] | None = None,
        conversation_id: str | None = None,
        effort: Effort | None = None,
    ) -> str:
        """Ask Gemini a question or give it a reading task, through the Antigravity
        CLI on the user's Google AI Pro plan (no API cost; uses the plan's limits).

        Good for a second opinion on code or a design, reviewing local files passed
        in `paths`, and long reasoning. The text of each file up to 20 000
        characters goes into the prompt, so pass the files themselves; Gemini
        can't open folders or larger files on its own when the Antigravity CLI
        runs headless. Gemini runs read-only: it can search the web but cannot
        change files or run commands. For web research with cited sources use
        gemini_research; to let Gemini edit a folder use gemini_code.

        Args:
            prompt: The question or task.
            model: Model id from gemini_models (e.g. "gemini-3.8-flash-medium");
                default is agy's (or GEMINI_PRO_AGY_MODEL).
            paths: Local files for Gemini to read; their text is sent with the
                prompt (about 22 000 characters in all).
            conversation_id: Continue an earlier gemini_ask/gemini_research chat.
            effort: Reasoning effort: low, medium, high, xhigh or max.

        Returns:
            Gemini's answer and a conversation_id for follow-ups.
        """
        try:
            return format_result(
                await ask(
                    settings,
                    prompt,
                    model=model,
                    conversation_id=conversation_id,
                    paths=paths,
                    effort=effort,
                )
            )
        except AgyError as e:
            return f"Error: {e}"

    @mcp.tool(annotations=READ_ONLY)
    async def gemini_research(
        question: str,
        model: str | None = None,
        effort: Effort | None = None,
    ) -> str:
        """Research a question on the live web with Gemini and Google Search, and
        get an answer that cites its sources. Use it for current facts, releases,
        prices, docs or comparisons that may be newer than your training data.

        Runs through the Antigravity CLI on the user's Google AI Pro plan: no API
        cost, uses the plan's limits. Read-only. Gemini prefers official sources,
        cross-checks key facts and says when sources disagree. Usually takes one
        to three minutes. For questions about local files use gemini_ask instead.

        Args:
            question: What to find out, with context that narrows it, e.g.
                "What changed in Flutter 3.47 for Android builds?".
            model: Model id from gemini_models, e.g. "gemini-4-argon-high";
                omit for agy's default (or GEMINI_PRO_AGY_MODEL).
            effort: Reasoning effort: "low", "medium", "high", "xhigh" or "max".

        Returns:
            The answer followed by a "Sources" list of URLs, and a conversation_id;
            pass it to gemini_ask to ask follow-up questions in the same chat.
        """
        try:
            return format_result(
                await ask(
                    settings,
                    RESEARCH_PROMPT.format(question=question),
                    model=model,
                    effort=effort,
                    tool="gemini_research",
                )
            )
        except AgyError as e:
            return f"Error: {e}"

    @mcp.tool(
        annotations=ToolAnnotations(
            title="Gemini edits code in a new git worktree (sends code to Google)",
            # Writes only to a new worktree and branch; existing files are not changed.
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=True,
        )
    )
    async def gemini_code(
        task: str,
        folder: str,
        model: str | None = None,
        agent: str | None = None,
        effort: Effort | None = None,
        conversation_id: str | None = None,
        worktree: str | None = None,
    ) -> str:
        """Delegate a coding task to Gemini through the Antigravity agent on the
        user's Google AI Pro plan (no API cost). Gemini reads the repository and
        EDITS files, but only in a NEW git worktree on a new branch: the user's
        checkout and current branch are never touched. Returns the diff to review.

        Before calling, tell the user that the repository's tracked files will be
        readable by Google's Gemini, and get their OK. `folder` must be inside a git
        repository with a clean working tree (commit or stash first). Gemini can't
        run terminal commands here, so run the tests in the worktree afterwards.
        Antigravity CLI 1.5 can't get approval for file access when it runs
        headless; then this tool returns agy's explanation and an empty diff.

        Good for a well-defined change: fix a bug, add tests, refactor a module.
        For read-only questions use gemini_ask; for a task on a GitHub repo that
        should end in a pull request use jules_start.

        Args:
            task: What to change and how to know it is done, e.g. "Add unit tests
                for parse_date in utils/dates.py; all tests must pass".
            folder: Absolute path of the project folder (in a clean git repository).
            model: Model id from gemini_models; omit for agy's default.
            agent: Name of an Antigravity agent from gemini_agents to run the task.
            effort: Reasoning effort: "low", "medium", "high", "xhigh" or "max".
            conversation_id: Continue an earlier gemini_code or gemini_ask chat.
            worktree: The worktree path an earlier gemini_code call returned, to
                continue in it (e.g. to ask for fixes to the previous change).

        Returns:
            Gemini's summary, the branch and worktree it used, the diff, and a
            conversation_id for follow-up requests; or an error.
        """
        try:
            path = Path(folder).expanduser().resolve()
            if not path.is_dir():
                return f"Error: folder not found: {path}"
            guard.check_folder(path)
            tree = await (worktree_mod.reopen(worktree) if worktree else worktree_mod.create(path))
        except (guard.OutboundRefused, worktree_mod.WorktreeError) as e:
            return f"Error: {e}"
        try:
            result = await ask(
                settings,
                task,
                model=model,
                conversation_id=conversation_id,
                effort=effort,
                mode="accept-edits",
                agent=agent,
                cwd=tree.cwd,
                tool="gemini_code",
            )
            answer = format_result(result)
        except AgyError as e:
            answer = f"Error: {e}"
        try:
            stat, patch = await worktree_mod.diff(tree)
            if not patch.strip() and not worktree:
                await worktree_mod.remove(tree)
                return answer + "\n\nGemini changed no files; the worktree was removed."
            return answer + "\n\n" + worktree_mod.report(tree, stat, patch)
        except worktree_mod.WorktreeError as e:
            return answer + f"\n\nCould not read the changes in {tree.path}: {e}"

    @mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True))
    async def gemini_agents() -> str:
        """List the custom Antigravity agents the user has made or installed, such
        as a "reviewer" or "test-writer" agent with its own instructions.
        Read-only, free and quick. Call it before gemini_code when the user wants
        a task done by a specific agent.

        Returns:
            The agent names and descriptions as the Antigravity CLI prints them; pass
            a name as `agent` to gemini_code. "No custom agents." if there are none.
        """
        if not settings.agy_path:
            return f"Error: {INSTALL_HINT}"
        try:
            out = await run_agy([settings.agy_path, "agents"], Path.cwd(), 60)
        except AgyError as e:
            return f"Error: {e}"
        return out.strip() or "No custom agents."

    @mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True))
    async def gemini_models() -> str:
        """List the models the user's Google account can use through the Antigravity
        CLI, e.g. Gemini 4 Argon and Gemini 3.8 Flash at several thinking levels.
        Read-only, free and quick. Call it when the user asks for a specific or
        stronger model; otherwise the gemini_* tools use agy's default.

        Returns:
            One "id — name" line per model, e.g. "gemini-4-argon-high — Gemini 4
            Argon (High)". Pass the id as `model` to gemini_ask, gemini_research or
            gemini_code.
        """
        if not settings.agy_path:
            return f"Error: {INSTALL_HINT}"
        try:
            out = await run_agy([settings.agy_path, "models"], Path.cwd(), 60)
        except AgyError as e:
            return f"Error: {e}"
        models = parse_models(out)
        if not models:
            return f"No models listed. agy said: {out.strip()[:500]}"
        return "\n".join(f"{model_id} — {name}" for model_id, name in models)
