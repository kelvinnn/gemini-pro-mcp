---
description: Create a video with Google Flow credits (any length) or the Gemini API, and join clips locally
argument-hint: "<video idea> [duration, aspect ratio, or 'flow'/'api']"
---

Create a video using the gemini-pro MCP server:

$ARGUMENTS

1. Decide the right tool and settle the parameters with the user before spending anything:
   - **Google Flow (`flow_make_video`)**: uses the user's monthly Google AI Pro Flow
     credits and handles any length (multi-clip, stitched into one `.mp4`). Needs the
     browser tools (`flow_*`). The idea is also sent to Gemini to plan the shots.
   - **Gemini API (`video_generate` / `video_edit`)**: billed to the user's Google Cloud
     project via `GEMINI_API_KEY`, about 8 seconds per clip. Clips can be joined
     locally for free with `video_stitch`.
2. **Ask first.** Show the user the prompt, duration, aspect ratio, any local images or
   videos that will be uploaded (by path), and the estimated credits or dollars. Wait
   for a yes.
3. For Flow: call `flow_make_video` once to get the plan and estimate (nothing is
   spent), show it, and only after the user approves that amount call it again with
   `approved_credits`. Then check progress with `flow_job`.
4. The server refuses spending over the per-call and per-day caps. If it does, tell the
   user; don't split the work up to get around a cap.
5. Never blindly retry a paid generation: if saving or downloading fails, use
   `video_check` with the returned id (or `flow_collect` for Flow).
6. Report the final saved file path and the credits or cost used.

If the video/flow tools are not available yet because the gemini-pro server is still
connecting, tell the user it is starting up and ask them to try again shortly.

If `flow_make_video` is missing, the browser tools are not enabled. Point the user to
the "Browser tools" section of the fork's README; they sign in to Google themselves,
then restart Claude Code.
