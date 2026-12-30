"""Drive the real MCP server over stdio, as Claude does."""
import asyncio, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
ROOT = Path(__file__).parents[1]
async def main():
    async with stdio_client(StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")])) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            print("tools:", [t.name for t in (await s.list_tools()).tools])
            for name, args in [("houdini_status", {}), ("houdini_list_shots", {}), ("houdini_check_vex", {"code": "@P.y = sin(@Time)"}),
                               ("houdini_write_shot", {"shot": "zz_bad", "source": '[[nodes]]\nname="a"\nvex="@P = ;"'}),
                               ("houdini_build_shot", {"shot": "burst", "params": {"count": 200}})]:
                out = await s.call_tool(name, args)
                print("\n#", name, "ERROR" if out.is_error else "ok", "\n", out.content[0].text[:420])
    assert not (ROOT / "shots/zz_bad.toml").exists()
asyncio.run(main())
