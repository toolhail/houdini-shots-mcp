"""Drive the real MCP server over stdio, as Claude does."""
import asyncio, os, sys, tempfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
ROOT = Path(__file__).parents[1]
TEMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
GOOD = '[[nodes]]\nname="a"\ntype="box"\n'
async def main():
    async with stdio_client(StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")], env={**os.environ, "HOUDINI_SHOTS_OUT": TEMP.name})) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            print("tools:", [t.name for t in (await s.list_tools()).tools])
            for name, args in [("houdini_status", {}), ("houdini_list_shots", {}), ("houdini_check_vex", {"code": "@P.y = sin(@Time)"}),
                               ("houdini_write_shot", {"shot": "zz_bad", "source": '[[nodes]]\nname="a"\nvex="@P = ;"'}),
                               ("houdini_build_shot", {"shot": "burst", "params": {"count": 200}})]:
                out = await s.call_tool(name, args)
                print("\n#", name, "ERROR" if out.is_error else "ok", "\n", out.content[0].text[:420])
            # Saving over an example keeps the example and puts the new one in the person's own folder.
            before = {p.name: p.read_bytes() for p in (ROOT / "shots").iterdir()}
            assert (await s.call_tool("houdini_write_shot", {"shot": "mug", "source": GOOD})).is_error
            saved = await s.call_tool("houdini_write_shot", {"shot": "mug", "source": GOOD, "overwrite": True})
            assert not saved.is_error, saved.content[0].text
            assert (await s.call_tool("houdini_read_shot", {"shot": "mug"})).content[0].text.strip() == GOOD.strip()
            assert before == {p.name: p.read_bytes() for p in (ROOT / "shots").iterdir()}
    assert [p.name for p in (Path(TEMP.name) / "shots").iterdir()] == ["mug.toml"]
asyncio.run(main())
