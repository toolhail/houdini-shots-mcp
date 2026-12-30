"""Compile wrangle VEX with Houdini's vcc. Needs no licence and no running Houdini."""
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import tool
from .lang import prelude

TYPES = {"f": "float", "i": "int", "v": "vector", "p": "vector4", "u": "vector2", "s": "string",
         "2": "matrix2", "3": "matrix3", "4": "matrix", "d": "dict"}
KNOWN = {**dict.fromkeys("P N Cd v up accel force rest scale uv w torque".split(), "v"),
         **dict.fromkeys("orient rot".split(), "p"),
         **dict.fromkeys("ptnum primnum vtxnum numpt numprim numvtx elemnum numelem id ix iy iz resx resy resz".split(), "i"),
         **dict.fromkeys("name instance shop_materialpath".split(), "s")}
TOKENS = re.compile(r"""(?P<skip>//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')"""
                    r"""|(?<![\w.])(?P<type>[fivpus234d])?(?P<arr>\[\])?@(?P<name>[A-Za-z_]\w*)""", re.S)


def to_cvex(snippet: str, line: int = 1, before: str = "") -> str:
    """Turn @attribute syntax into parameters of a plain CVEX function."""
    bound: dict[str, tuple[str, bool]] = {}

    def swap(match):
        if match["skip"]:
            return match[0]
        name = match["name"]
        base = re.sub(r"^opinput\d_", "", name)
        kind = match["type"] or ("i" if base.startswith("group_") else KNOWN.get(base, "f"))
        if match["type"] or name not in bound:
            bound[name] = (kind, bool(match["arr"]))
        return f"_b_{name}"

    body = TOKENS.sub(swap, snippet)
    library = prelude(before + snippet) + before
    params = []
    for name, (kind, array) in bound.items():
        default = "{}" if array or kind == "d" else '""' if kind == "s" else "0"
        params.append(f"export {TYPES[kind]} _b_{name}{'[]' if array else ''} = {default}")
    return f'#include <math.h>\ncvex snippet({"; ".join(params)})\n{{\n#line 1 "library"\n{library}\n#line {line} "code"\n{body}\n}}\n'


def check(snippet: str, line: int = 1, before: str = "") -> list[str]:
    """Return compiler errors and warnings; an empty list means it compiles."""
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "wrangle.vfl"
        source.write_text(to_cvex(snippet, line, before), encoding="utf-8")
        run = subprocess.run([str(tool("vcc")), str(source), "-o", str(source.with_suffix(".vex"))],
                             capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, cwd=folder)
        lines = [line.strip().replace("_b_", "@").replace(str(source), "code")
                 for line in (run.stdout + run.stderr).splitlines() if line.strip()]
        if run.returncode and not lines:
            lines = [f"vcc failed with exit code {run.returncode}"]
        return lines


def check_spec(spec: dict) -> dict[str, list[str]]:
    nodes = [n for n in spec["nodes"] if "vex" in n]
    with ThreadPoolExecutor(4) as pool:
        results = pool.map(lambda n: check(n["vex"], n.get("line", 1), n.get("before", "")), nodes)
        return {n["name"]: r for n, r in zip(nodes, results) if r}
