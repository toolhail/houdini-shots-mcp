"""Needs a Houdini licence. Tweak, stills, movie and a new shot through the real MCP server."""
import asyncio, json, sys, time
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
ROOT = Path(__file__).parents[1]
NEW = '''title = "Test wave"
frames = 24
[params]
height = { default = 0.4, min = 0.0, max = 5.0 }
[[nodes]]
name = "sheet"
type = "grid"
parms = { size = [6.0, 6.0], rows = 80, cols = 80 }
[[nodes]]
name = "wave"
inputs = ["sheet"]
vex = "@P.y = sin(@P.x * 3 + @Time * 6) * chf('../../height') + 0.4;"
'''
async def main():
    async with stdio_client(StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")])) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            async def do(name, **args):
                clock = time.time(); out = await s.call_tool("houdini_" + name, args)
                text = out.content[0].text
                print(name, "ERROR" if out.is_error else "ok", f"{time.time()-clock:.1f}s", [c.type for c in out.content], text[-300:].replace("\n", ""), flush=True)
                assert not out.is_error; return text
            if (ROOT / "shots/zz_wave.toml").exists(): (ROOT / "shots/zz_wave.toml").unlink()
            guide = (ROOT / "guide/language.md").read_text(encoding="utf-8")
            await do("guide")
            hello = guide.split("```shot\n")[1].split("```")[0]
            made = await do("make_shot", shot="zz_hello", source=hello)
            assert json.loads(made)["clean"]
            await do("explore", instance="zz_hello", frame=20, variations=[{"height": 0.2}, {"height": 1.5}])
            assert "wind" in await do("node_help", kind="pyrosolver", search="wind")
            assert "points" in await do("inspect", path="/obj/zz_hello/geo/boxes")
            assert json.loads(await do("python", code="result = hou.fps()"))["result"] == 24
            hip = ROOT / ".run" / "loop_test.hipnc"; hip.unlink(missing_ok=True)
            await do("save_scene", path=str(hip))
            assert "zz_hello" in await do("open_scene", path=str(hip))
            hip.unlink(missing_ok=True); (ROOT / "shots/zz_hello.shot").unlink()
            await do("write_shot", shot="zz_wave", source=NEW)
            assert not json.loads(await do("build_shot", shot="zz_wave", replace=True))["problems"]
            assert json.loads(await do("tweak_shot", instance="zz_wave", params={"height": 0.9}))["controls"]["height"] == 0.9
            assert json.loads(await do("check_shot", instance="zz_wave"))["clean"]
            await do("render_stills", instance="zz_wave", frames=[12], width=320, samples=4)
            job = json.loads(await do("render_movie", instance="zz_wave", first=1, last=4, engine="karma_cpu", width=320, samples=2))["job"]
            while (state := json.loads(await do("movie_status", job=job)))["state"] == "running": await asyncio.sleep(3)
            assert state["state"] == "finished" and Path(state["movie"]).stat().st_size > 1000
            (ROOT / "shots/zz_wave.toml").unlink()
asyncio.run(main())
print("loop OK")
