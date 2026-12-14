---
description: Hand a task on a GitHub repository to Jules, Google's cloud coding agent
argument-hint: "<task>"
---

Start a Jules session for this task, using the jules_* tools of the gemini-pro MCP
server:

$ARGUMENTS

1. Call `jules_sources`. Pick the repository that matches this project's git
   remote. If none matches, or several could, ask the user which one. Jules only
   accepts repositories listed in `GEMINI_PRO_JULES_REPOS`; if this one isn't, tell the
   user (only they can add it) and stop.
2. Write the task as a prompt with acceptance criteria, for example "tests pass" or
   "endpoint returns 400 on bad input". Put in only what Jules needs: no keys, tokens
   or personal data.
3. **Ask first.** Show the user the repository, the branch (default `main`), the full
   prompt, and whether Jules may open a pull request. Say that Jules (Google) will
   read and change that repository in the cloud. Wait for a yes.
4. Call `jules_start` (it always waits for plan approval). Set `create_pr` only if the
   user wants a pull request.
5. Give the user the session link. Later, show them the plan from `jules_status` and
   call `jules_approve_plan` only after they approve that plan. Don't poll in a loop.

If the jules_* tools are not available yet because the gemini-pro server is still
connecting, tell the user it is starting up and ask them to run the command again
shortly.
