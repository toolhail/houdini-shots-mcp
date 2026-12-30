---
name: houdini-shots
description: Turn plain requests into Houdini work with the houdini-shots MCP server. Use for modeling, FX, particles, smoke, shaders, lighting, comp and motion graphics in Houdini, for fixing stepping or jitter, and for opening or inspecting .hip scenes.
---

# Houdini Shots

Needs the `houdini-shots` MCP server (tools named `houdini_...`).

The person speaks in plain words. Answer in plain words too, and show code only if asked.

1. Call `houdini_start` with their request. It returns the format, close examples and the right guide page.
2. Pick sensible defaults instead of asking many questions, and say what you picked.
3. Write the shot, keep their request in its `prompt` line, and send it to `houdini_make_shot`. Look at the picture, not
   only at `clean: true`.
4. Fix one thing at a time. Expose doubtful numbers as controls and compare them with `houdini_explore`.
5. Check motion at three or more frames, including two neighbours. Turn turbulence off when hunting for stepping.
6. Render with `houdini_render_movie` once the stills are right.

Rules that save time:

- Work motion out from `@Time`. Use a solver only when things must touch, stack or flow.
- Never guess node or setting names. Ask `houdini_node_help`.
- Seed random values with `i@id` or a fixed number, never with a point number that can change.
- In someone else's scene: `houdini_inspect` first, save under a new name, then change it.
- Say what was measured and what was only looked at.
