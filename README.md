# Houdini Shots

Describe a shot in plain words and let your AI agent build it in Houdini: modeling, FX, shaders, lighting and comp.

In Claude Code: `claude plugin install houdini-shots --marketplace toolhail/houdini-shots-mcp` ([other apps and requirements](#setup))

![Neon sign, enamel mug, comet, night city](media/shots.jpg)

You write a prompt:

> A pink neon sign saying OPEN on a brick wall at night, with glow and a slight film look.

The agent builds the scene, tests it, renders it and looks at the picture. A small test picture usually takes 5 to 15
seconds once Houdini is running. Then keep talking: *"warmer light"*, *"flicker less"*, *"show me four versions"*,
*"render it"*.

Other prompts that ship with their finished scenes:

- Model a camping mug with chipped blue enamel and light it like a product photo.
- A small city at night seen from a low helicopter, lit windows, wet streets.
- A very fast glowing comet that spins, bounces sparks off the ground and leaves a trail with no gaps.
- A fast spinning rocket flying low over the desert with a thick smoke trail.
- A thick red liquid crown splash in slow motion.

Everything is a normal Houdini scene with sliders. Open it, change it, keep working by hand.

## How it stays quick

Your prompt is matched to the closest finished scenes and FX notes. The agent gets those in one call, writes a short text
with VEX, MaterialX shaders and comp nodes, and gets back a tested picture in the next. You never have to read that text,
but it is short if you want to: see [guide/language.md](guide/language.md).

## Fast emitters without substeps

Each particle gets its own exact birth moment, and takes its position, spin and speed from the emitter at that moment.
Flight and bounces are then solved in the world. Largest gap along the path of a fast, spinning emitter:

| Births | Gap |
|---|---|
| On frames | 2.27 m |
| 100 substeps | 0.023 m |
| Exact, no substeps | 0.004 m |

More in [guide/fast_emitters.md](guide/fast_emitters.md) and [guide/fast_smoke.md](guide/fast_smoke.md).

## Setup

Needs Houdini with any licence, [uv](https://docs.astral.sh/uv/), and an agent that supports MCP. Built and tested on
Windows with Houdini 21.0. Paths for Linux and macOS are included but untested.

**Claude Code:** with `uv` and Python 3.11 or newer already installed, run

```
claude plugin install houdini-shots --marketplace toolhail/houdini-shots-mcp
```

then restart Claude Code. If it does not know `--marketplace`, update Claude Code, or run `claude plugin marketplace add toolhail/houdini-shots-mcp`
and `claude plugin install houdini-shots@houdini-shots`. If the tools are missing the first time, the download was still running: open `/mcp` and
reconnect. Get new versions with `claude plugin marketplace update houdini-shots` and `claude plugin update houdini-shots@houdini-shots`. To work in your open Houdini window as well, also follow steps 1 and 3 below.

**Apps that open `.mcpb` files, such as Claude Desktop:** download the file from
[Releases](https://gitlab.com/naokioleo/houdini-shots-mcp/-/releases) and open it.

**Everything else:**

1. `git clone https://gitlab.com/naokioleo/houdini-shots-mcp.git`, then run in that folder: `uv sync`
2. Add the server to your agent. For Claude Code:
   `claude mcp add --scope user houdini-shots -- uv run --directory <this folder> server.py`
3. Optional: `uv run install.py`, then restart Houdini, to work in your open Houdini window. Without it a hidden Houdini
   starts when needed and quits after 30 idle minutes. Undo with `uv run install.py --remove`.
4. Optional, for Claude: copy `skills/houdini-shots` to `~/.claude/skills/`.

The newest Houdini is used. Set `HOUDINI_SHOTS_HFS` to an install folder to choose another, and `HOUDINI_SHOTS_OUT` to save
somewhere else than `Houdini Shots` in your home folder. Shots you made with 0.2.1 or older stay in `shots` and still work. Working in the window needs
a Houdini with Python 3.11.

Houdini Apprentice adds a watermark and limits renders to 1280 x 720. The first `karma_xpu` frame takes about a minute.

## Tools

| Tool | Does |
|---|---|
| `houdini_start` | Turn a plain request into the examples and notes needed to build it |
| `houdini_make_shot` | Check, save, build, test and picture a shot in one call |
| `houdini_explore` | One frame with several settings, on one sheet |
| `houdini_tweak_shot`, `houdini_check_shot`, `houdini_render_stills` | Adjust, test, look |
| `houdini_render_movie`, `houdini_movie_status` | mp4 in the background |
| `houdini_guide` | Language reference and FX answers |
| `houdini_node_help` | Real settings of any node, from your Houdini |
| `houdini_open_scene`, `houdini_inspect`, `houdini_save_scene` | Work with existing scenes |
| `houdini_python` | Anything else |
| `houdini_list_shots`, `houdini_read_shot`, `houdini_write_shot`, `houdini_build_shot`, `houdini_check_vex`, `houdini_status` | The single steps |

Agents that show MCP prompts also get six starters: `scene`, `model`, `fx`, `shader`, `light` and `comp`. In Claude Code, for
example: `/mcp__houdini-shots__model a brass desk lamp`.

## What it runs and sends

- Starts one small server on your computer with `uv`. The first start downloads the Python packages pinned in `uv.lock` from PyPI.
- Starts your own Houdini in the background when a shot needs it, and Houdini's own movie tools.
- Saves shots and renders in `Houdini Shots` in your home folder, and connection details in `.houdini_shots` beside it.
- Sends nothing to us or anyone else: no account, no tracking. The agent you use sees your prompts and the pictures.

## Safety

- The listener inside Houdini accepts connections from your own computer only, with a token that changes every run.
- `houdini_python` lets the agent run any code Houdini can. Set `HOUDINI_SHOTS_PYTHON=0` in Houdini's environment to
  turn it off. Shot files can still create any node, including ones that run code, so read shots and scenes from strangers first.

## Limits

- `emit` handles a flat ground only, and its particles do not affect each other. The guide says what to do beyond that.
- Comp works on the finished picture. Separate passes such as depth are not wired in yet.
- Smoke depends on earlier frames, so late frames take longer the first time.

## Tests

No Houdini licence needed: `check_core.py`, `check_language.py`, `check_vex.py`, `check_mcp.py`, `check_guide.py`. With one: `check_houdini.py`,
`check_loop.py`, `check_emit.py`, `check_object.py`, `check_smoke.py`, `check_guide.py --build`. Run each with `uv run tests/<name>`.

Problems or questions: hello@toolhail.com

MIT licence. Not affiliated with SideFX. Houdini is their trademark. Reading list: [guide/sources.md](guide/sources.md).
