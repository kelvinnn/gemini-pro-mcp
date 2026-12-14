---
description: Compare Claude's view with Gemini's independent second opinion on a design, architecture or bug
argument-hint: "<question or decision> [file paths]"
---

Get an independent second opinion from Gemini through `gemini_ask` (runs on the user's
Google AI Pro plan, no API cost) and compare both perspectives:

$ARGUMENTS

1. Read the relevant local files yourself and form your own concise position first.
2. Plan what to send:
   - `paths`: the exact files involved (up to 20 000 characters per file, ~22 000
     total; split across calls if larger). Leave out files with secrets or personal data;
   - `prompt`: the user's question stated neutrally. Do NOT steer Gemini toward your own
     conclusion. Ask for concrete trade-offs, hidden failure modes and a recommendation.
     Note any context from this conversation you put in it.
3. **Ask first.** Show the user the file paths and a one-line summary of the context in
   the prompt, say they go to Gemini (Google) through the Antigravity CLI, and wait for
   a yes. Send nothing they did not approve.
4. Call `gemini_ask`. Verify Gemini's claims against the actual code before repeating
   them.
5. Present a structured comparison:
   - **Where we agree**
   - **Where we disagree** (with evidence from the code)
   - **Recommended next step**
6. Keep the returned `conversation_id` so the user can follow up in the same thread.

If `gemini_ask` is not available yet because the gemini-pro server is still connecting,
tell the user it is starting up and ask them to run the command again shortly. Don't
present your own opinion as Gemini's.
