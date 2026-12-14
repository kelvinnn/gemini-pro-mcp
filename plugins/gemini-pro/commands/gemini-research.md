---
description: Research a question on the live web with Gemini and Google Search, with sources
argument-hint: "<question>"
---

Research this question with the `gemini_research` tool of the gemini-pro MCP server:

$ARGUMENTS

1. If the question is empty or too vague to search, ask the user one short question
   to narrow it.
2. Write the exact question you will send. If you add context from this conversation
   or project (versions, platform, language, names), keep it to what the search needs
   and leave out anything private (code, keys, internal names, personal data).
3. **Ask first.** Show the user that question and say it goes to Gemini (Google)
   through the Antigravity CLI, on their plan's limits. Wait for a yes. If the question is exactly
   what the user typed, with nothing added, you may send it without asking.
4. Call `gemini_research`. Give the answer in a few short paragraphs or a list, with
   the sources as links. Point out where sources disagree, and any source that looks
   stale.
5. Keep the returned `conversation_id`. For a follow-up, ask again before sending it
   with `gemini_ask`.

If `gemini_research` is not available yet because the gemini-pro server is still
connecting, tell the user it is starting up and ask them to run the command again
shortly. Don't answer from memory or from other tools instead.
