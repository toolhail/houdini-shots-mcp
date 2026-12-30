"""MCP server for code-first Houdini shots."""
import asyncio
import json
import subprocess
import time
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from shotkit import client, recipes, spec as specs, vexcheck
from shotkit.config import GUIDE, HFS, RENDERS, SHOTS, tool

mcp = MCPServer("houdini_shots_mcp", instructions="""Turn plain-language requests into Houdini scenes: modeling, FX, shaders, lighting, comp.
The person writes a prompt. You translate it into a short shot text, and they never need to see that text.
1. houdini_start(request) returns everything needed: the closest working examples, the format and the matching guide page.
2. Write the shot, with their request kept in its prompt line, and send it to houdini_make_shot. It checks, builds, tests
   and returns pictures in one call.
3. Look at the picture. Fix what does not match the request, then show the result and describe it in plain words.
4. For changes, use houdini_tweak_shot for sliders, houdini_explore to compare looks, or send a new version.
5. houdini_render_movie makes the final mp4.
Never guess a node's settings: houdini_node_help lists them from the running Houdini.
Ask at most one question before the first picture. Pick sensible defaults and say what you picked.
For someone else's scene use houdini_open_scene and houdini_inspect; houdini_python covers whatever has no tool.""")

READ = {"readOnlyHint": True, "openWorldHint": False}
EDIT = {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
Instance = Annotated[str, Field(description="Name of the built shot in the scene, e.g. 'hero_burst'")]
Params = Annotated[dict[str, Any], Field(description="Control values by name, e.g. {\"count\": 4000, \"tint\": [1, 0.2, 0.1]}")]
Engine = Literal["preview", "karma_cpu", "karma_xpu"]
jobs: dict[str, dict] = {}


async def run(function, *args, **kwargs):
    try:
        return await asyncio.to_thread(function, *args, **kwargs)
    except (specs.ShotError, client.HoudiniError, FileNotFoundError, subprocess.TimeoutExpired) as error:
        raise ToolError(str(error)) from None


def as_json(value) -> str:
    return json.dumps(value, indent=1)


@mcp.tool(name="houdini_status", annotations={"title": "Houdini status", **READ})
async def status(start: Annotated[bool, Field(description="Start a hidden Houdini if none is connected")] = False) -> str:
    """Show whether Houdini is connected, its licence, the open scene and the shots built in it."""
    link = await run(client.connected)
    if not link and not start:
        return as_json({"connected": False, "install": str(HFS),
                        "note": "The next build starts a hidden Houdini. Open Houdini to work in its window instead."})
    return as_json({"connected": True, **await run(client.call, "scene")})


@mcp.tool(name="houdini_list_shots", annotations={"title": "List shot files", **READ})
async def list_shots() -> str:
    """List the shot files that can be built, with each one's controls, defaults and ranges."""
    result = {}
    for path in specs.files():
        try:
            shot, _ = specs.load(path.stem)
            result[path.stem] = {"title": shot["title"], "prompt": shot["prompt"], "description": shot["description"], "frames": shot["frames"],
                                 "controls": shot["params"]}
        except specs.ShotError as error:
            result[path.stem] = {"broken": str(error)}
    return as_json(result)


@mcp.tool(name="houdini_read_shot", annotations={"title": "Read a shot file", **READ})
async def read_shot(shot: Annotated[str, Field(description="Shot file name, e.g. 'burst'")]) -> str:
    """Return the source of a shot file, to learn the format or adapt it."""
    return (await run(specs.load, shot))[1]


def _save_shot(shot: str, source: str, overwrite: bool) -> dict:
    old = specs.find(shot)
    if old and not overwrite:
        raise specs.ShotError(f"'{shot}' already exists. Pass overwrite=true to replace it, or pick another name.")
    messages = vexcheck.check_spec(specs.parse(source))
    errors = {n: m for n, m in messages.items() if any("Error" in line or "failed" in line for line in m)}
    if errors:
        raise specs.ShotError("Not saved, the VEX does not compile:\n" + as_json(errors))
    path = SHOTS / f"{shot}{'.shot' if specs.is_language(source) else '.toml'}"
    SHOTS.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    if old and old != path and old.parent == SHOTS:  # the examples stay
        old.unlink()
    return {"saved": str(path), "vex_warnings": messages}


@mcp.tool(name="houdini_write_shot", annotations={"title": "Write a shot file", **EDIT, "destructiveHint": True})
async def write_shot(
    shot: Annotated[str, Field(description="File name without extension, e.g. 'glass_rain'")],
    source: Annotated[str, Field(description="Shot language source (see houdini_guide language), or TOML", max_length=200_000)],
    overwrite: Annotated[bool, Field(description="Replace an existing shot file")] = False,
) -> str:
    """Validate a shot, compile its VEX and save it. Nothing is saved if there are errors.

    To write, build and look in one step, use houdini_make_shot instead.
    """
    def work():
        return as_json(_save_shot(shot, source, overwrite))
    return await run(work)


@mcp.tool(name="houdini_check_vex", annotations={"title": "Check VEX", **READ})
async def check_vex(code: Annotated[str, Field(description="Wrangle code, @attributes allowed", max_length=100_000)]) -> str:
    """Compile a wrangle snippet and return the compiler's messages. Works without Houdini running."""
    messages = await run(vexcheck.check, code)
    return as_json({"compiles": not any("Error" in m or "failed" in m for m in messages), "messages": messages})


@mcp.tool(name="houdini_build_shot", annotations={"title": "Build a shot", **EDIT, "destructiveHint": True})
async def build_shot(
    shot: Annotated[str, Field(description="Shot file to build, from houdini_list_shots")],
    instance: Annotated[str | None, Field(description="Name in the scene; defaults to the shot name")] = None,
    params: Params = {},
    replace: Annotated[bool, Field(description="Rebuild if this instance exists, losing manual edits inside it")] = False,
) -> str:
    """Build a shot in the open scene with its camera, lights and materials. Also sets the scene's fps and frame range."""
    _, text = await run(specs.load, shot)
    return as_json(await run(client.call, "build", shot_text=text, instance=instance or shot, params=params, replace=replace))


@mcp.tool(name="houdini_tweak_shot", annotations={"title": "Change shot controls", **EDIT, "idempotentHint": True})
async def tweak_shot(instance: Instance, params: Params) -> str:
    """Change controls on a built shot without rebuilding it. Returns all control values and any cook problems."""
    return as_json(await run(client.call, "tweak", instance=instance, params=params))


@mcp.tool(name="houdini_check_shot", annotations={"title": "Check a shot", **READ})
async def check_shot(
    instance: Instance,
    frames: Annotated[list[int] | None, Field(description="Frames to check; defaults to 9 across the shot", max_length=40)] = None,
) -> str:
    """Cook frames without rendering. Finds node errors, empty or broken geometry, and shots that miss the camera."""
    return as_json(await run(client.call, "check", instance=instance, frames=frames))


@mcp.tool(name="houdini_render_stills", annotations={"title": "Render stills", **EDIT})
async def render_stills(
    instance: Instance,
    frames: Annotated[list[int], Field(description="Frames to render, e.g. [1, 40, 90]", min_length=1, max_length=6)],
    engine: Annotated[Engine, Field(description="karma_cpu and karma_xpu show real lighting; preview is a rough viewport image")] = "karma_cpu",
    width: Annotated[int, Field(ge=160, le=1280)] = 640,
    samples: Annotated[int, Field(description="Karma samples per pixel", ge=1, le=1024)] = 32,
):
    """Render a few frames and return the pictures so the look can be judged."""
    content: list = []
    for frame in frames:
        path = RENDERS / specs.valid_name(instance, "instance name") / "stills" / f"{engine}_{frame:04d}.png"
        done = await run(client.call, "render_frame", instance=instance, frame=frame, path=str(path), width=width,
                         height=round(width * 9 / 16 / 2) * 2, engine=engine, samples=samples)
        content += [as_json(done), Image(path=path)]
    return content


async def _movie(job: dict, instance, first, last, fps, engine, width, height, samples):
    folder = RENDERS / instance / job["id"]
    try:
        for frame in range(first, last + 1):
            if job["cancel"]:
                job["state"] = "cancelled"
                return
            await asyncio.to_thread(client.call, "render_frame", 3600, instance=instance, frame=frame,
                                    path=str(folder / f"{frame:04d}.png"), width=width, height=height,
                                    engine=engine, samples=samples)
            job["done"] += 1
        movie = folder / f"{instance}.mp4"
        result = await asyncio.to_thread(subprocess.run, [
            str(tool("hffmpeg")), "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(fps), "-start_number",
            str(first), "-i", str(folder / "%04d.png"), "-c:v", "libopenh264", "-b:v", "12M", "-pix_fmt", "yuv420p",
            str(movie)], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
        if result.returncode:
            raise RuntimeError(f"Frames are in {folder}, but the movie failed: {result.stderr[-800:]}")
        job.update(state="finished", movie=str(movie))
    except Exception as error:
        job.update(state="failed", error=str(error))
    finally:
        job["seconds"] = round(time.time() - job.pop("began"))


@mcp.tool(name="houdini_start", annotations={"title": "Start from a plain request", **READ})
async def start_here(
    request: Annotated[str, Field(description="What the person wants, in their own words, e.g. 'a rusty robot in the rain'",
                                  max_length=4000)],
    examples: Annotated[int, Field(description="How many full examples to return", ge=1, le=4)] = 2,
) -> str:
    """Call this first. Turns a plain-language request into everything needed to write the scene in one go.

    Returns the shot format, the closest working examples with the prompts they came from, and the matching guide page.
    """
    found = await run(recipes.start, request, examples)
    parts = [found["language"]]
    parts += [f"# Example: {name}\n```shot\n{source.strip()}\n```" for name, source in found["examples"].items()]
    parts += list(found["guide"].values())
    parts.append("# More\nhoudini_read_shot: " + as_json(found["other_examples"]) + "\nhoudini_guide: " + ", ".join(found["other_guides"]))
    return "\n\n".join(parts)


JOBS = {
    "scene": ("Build a whole scene", "Build a complete scene with models, materials, lights and a camera move"),
    "model": ("Model something", "Model this. Get proportions and edges right, bevel hard edges, and show it from a clear angle"),
    "fx": ("Make an effect", "Make this effect. Check neighbouring frames for stepping, popping and jitter"),
    "shader": ("Write a shader", "Write this material as a shader block, shown on a simple shape under neutral light"),
    "light": ("Light a scene", "Light this. Choose key, fill and edge lights that fit the mood, and compare at least two setups"),
    "comp": ("Finish the picture", "Finish the picture with a comp block: glow, colour, lens and grain only where they help"),
}


def _prompt(job: str, title: str, aim: str):
    @mcp.prompt(name=job, title=title, description=f"{title} in Houdini from a plain description")
    def ask(request: Annotated[str, Field(description="Say what you want in your own words")]) -> str:
        return (f"{aim}, in Houdini, from this request:\n\n{request}\n\nCall houdini_start with the request, write the shot, "
                "send it to houdini_make_shot, look at the picture and improve it until it matches. Explain the result in "
                "plain words, without showing code unless I ask.")


for _job, (_title, _aim) in JOBS.items():
    _prompt(_job, _title, _aim)


@mcp.tool(name="houdini_guide", annotations={"title": "Shot language and FX guide", **READ})
async def guide(topic: Annotated[str | None, Field(description="Topic name; leave out to list them")] = None) -> str:
    """Read the shot language reference or a worked answer to a hard FX problem."""
    topics = {p.stem: p for p in sorted(GUIDE.glob("*.md"))}
    if topic not in topics:
        listing = {n: p.read_text(encoding="utf-8").splitlines()[0].lstrip("# ") for n, p in topics.items()}
        return as_json({"topics": listing, **({"error": f"no topic '{topic}'"} if topic else {})})
    return topics[topic].read_text(encoding="utf-8")


@mcp.tool(name="houdini_make_shot", annotations={"title": "Make a shot in one step", **EDIT, "destructiveHint": True})
async def make_shot(
    shot: Annotated[str, Field(description="Name for the file and the scene instance. An earlier version is replaced")],
    source: Annotated[str, Field(description="Shot language source; see houdini_guide language", max_length=200_000)],
    frames: Annotated[list[int] | None, Field(description="Frames to picture; defaults to the middle one", max_length=6)] = None,
    engine: Engine = "karma_cpu",
    width: Annotated[int, Field(ge=160, le=1280)] = 480,
    samples: Annotated[int, Field(ge=1, le=256)] = 12,
):
    """Check, save, build, test and picture a shot in a single call. The quickest way to iterate."""
    began = time.time()
    saved = await run(_save_shot, shot, source, True)
    spec = await run(specs.parse, source)
    built = await run(client.call, "build", shot_text=source, instance=shot, params={}, replace=True)
    tested = await run(client.call, "check", instance=shot, frames=[1, max(1, spec["frames"] // 2), spec["frames"]])
    pictures = await render_stills(shot, frames or [max(1, spec["frames"] // 2)], engine, width, samples)
    summary = {"seconds": round(time.time() - began, 1), "clean": tested["clean"], "problems": tested["problems"],
               "frames": tested["frames"], "controls": built["controls"], "vex_warnings": saved["vex_warnings"]}
    return [as_json(summary), *(c for c in pictures if isinstance(c, Image))]


@mcp.tool(name="houdini_explore", annotations={"title": "Compare variations", **EDIT})
async def explore(
    instance: Instance,
    variations: Annotated[list[dict[str, Any]], Field(description="Control values for each picture, e.g. "
                                                      "[{\"speed\": 4}, {\"speed\": 9, \"seed\": 2}]", min_length=2, max_length=9)],
    frame: Annotated[int, Field(ge=1)],
    engine: Engine = "karma_cpu",
    samples: Annotated[int, Field(ge=1, le=256)] = 8,
):
    """Render one frame with several sets of controls and return them as one sheet, left to right then down.

    The shot's controls are put back afterwards.
    """
    before = next((s["controls"] for s in (await run(client.call, "scene"))["shots"] if s["instance"] == instance), None)
    if before is None:
        raise ToolError(f"No shot instance '{instance}' in the scene.")
    folder, paths = RENDERS / instance / "explore", []
    try:
        for index, values in enumerate(variations):
            await run(client.call, "tweak", instance=instance, params={**before, **values})
            paths.append(str(folder / f"{index + 1}.png"))
            await run(client.call, "render_frame", instance=instance, frame=frame, path=paths[-1], width=400, height=224,
                      engine=engine, samples=samples)
    finally:
        await run(client.call, "tweak", instance=instance, params=before)
    columns = 2 if len(paths) <= 4 else 3
    sheet = folder / "sheet.png"
    await run(subprocess.run, [str(tool("hoiiotool")), *paths, f"--mosaic:pad=4", f"{columns}x{-(-len(paths) // columns)}",
                               "-o", str(sheet)], capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    return [as_json({"order": variations}), Image(path=sheet)]


@mcp.tool(name="houdini_node_help", annotations={"title": "Look up a node", **READ})
async def node_help(
    kind: Annotated[str, Field(description="Node type such as 'pyrosolver', or words to search for")],
    context: Literal["sop", "obj", "dop", "vop", "lop", "rop", "cop", "chop", "top"] = "sop",
    search: Annotated[str, Field(description="Only settings containing this, e.g. 'wind'")] = "",
) -> str:
    """List a node type's real settings, defaults and choices from the running Houdini, or search for node types."""
    return as_json(await run(client.call, "node_help", kind=kind, context=context, search=search))


@mcp.tool(name="houdini_open_scene", annotations={"title": "Open a scene", **EDIT, "destructiveHint": True})
async def open_scene(path: Annotated[str, Field(description="Full path to a .hip, .hiplc or .hipnc file")],
                     discard: Annotated[bool, Field(description="Lose unsaved changes in the open scene")] = False) -> str:
    """Open an existing Houdini scene. Scenes can contain scripts, so only open files the user trusts."""
    return as_json(await run(client.call, "open_scene", path=path, discard=discard))


@mcp.tool(name="houdini_inspect", annotations={"title": "Inspect a node", **READ})
async def inspect_node(path: Annotated[str, Field(description="Node path, e.g. /obj/geo1/scatter1")],
                       depth: Annotated[int, Field(description="Levels of children to include", ge=0, le=3)] = 1) -> str:
    """Show a node's changed settings, connections, problems, children, and its geometry's size and attributes."""
    return as_json(await run(client.call, "inspect", path=path, depth=depth))


@mcp.tool(name="houdini_python", annotations={"title": "Run Python in Houdini", "readOnlyHint": False,
                                             "destructiveHint": True, "openWorldHint": True})
async def run_python(code: Annotated[str, Field(description="Python using hou and np. Set result to return a value",
                                                max_length=100_000)]) -> str:
    """Run Python inside Houdini, for anything the other tools do not cover. It can change files and the open scene."""
    return as_json(await run(client.call, "python", code=code))


@mcp.tool(name="houdini_render_movie", annotations={"title": "Render a movie", **EDIT})
async def render_movie(
    instance: Instance,
    first: Annotated[int, Field(ge=1)],
    last: Annotated[int, Field(description="Last frame, included", ge=1, le=5000)],
    engine: Engine = "karma_xpu",
    width: Annotated[int, Field(description="Houdini Apprentice is limited to 1280", ge=160, le=3840)] = 1280,
    samples: Annotated[int, Field(ge=1, le=4096)] = 128,
    fps: Annotated[int | None, Field(description="Defaults to the scene's fps", ge=1, le=120)] = None,
) -> str:
    """Start rendering frames to an mp4 in the background. Returns a job id for houdini_movie_status."""
    if last < first:
        raise ToolError("last must be the same as or after first.")
    await run(specs.valid_name, instance, "instance name")
    if any(job["state"] == "running" for job in jobs.values()):
        raise ToolError("A movie is already rendering. Wait for it, or cancel it with houdini_movie_status.")
    fps = fps or round((await run(client.call, "scene"))["fps"])
    if any(job["state"] == "running" for job in jobs.values()):
        raise ToolError("A movie is already rendering.")
    job_id = time.strftime("%Y%m%d_%H%M%S")
    job = jobs[job_id] = {"id": job_id, "state": "running", "instance": instance, "done": 0, "total": last - first + 1,
                          "cancel": False, "began": time.time()}
    job["task"] = asyncio.create_task(_movie(job, instance, first, last, fps, engine, width // 2 * 2, round(width * 9 / 32) * 2, samples))
    return as_json({"job": job_id, "frames": job["total"]})


@mcp.tool(name="houdini_movie_status", annotations={"title": "Movie progress", **EDIT})
async def movie_status(job: Annotated[str, Field(description="Job id from houdini_render_movie")],
                       cancel: Annotated[bool, Field(description="Stop after the current frame")] = False) -> str:
    """Show a movie render's progress, or stop it. Finished frames are kept."""
    if job not in jobs:
        raise ToolError(f"No job '{job}' since this server started. Known: {sorted(jobs)}.")
    jobs[job]["cancel"] |= cancel
    return as_json({k: v for k, v in jobs[job].items() if k not in ("task", "began")})


@mcp.tool(name="houdini_save_scene", annotations={"title": "Save the scene", **EDIT})
async def save_scene(path: Annotated[str, Field(description="Full path; .hipnc for Apprentice, .hiplc for Indie, else .hip")]) -> str:
    """Save the open Houdini scene. Refuses to overwrite a different existing file."""
    return as_json(await run(client.call, "save", path=path))


if __name__ == "__main__":
    mcp.run()
