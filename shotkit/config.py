"""Paths shared by the MCP server and by the code running inside Houdini."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "shots"
GUIDE = ROOT / "guide"
RUN = ROOT / ".run"
RENDERS = ROOT / "renders"


def _find_houdini() -> Path:
    """HOUDINI_SHOTS_HFS if set, otherwise the newest Houdini in the usual places."""
    chosen = os.environ.get("HOUDINI_SHOTS_HFS", "")
    if chosen and not chosen.startswith("${"):  # some apps pass an unset option through as its placeholder
        return Path(chosen)
    places = [(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Side Effects Software", "Houdini [0-9]*"),
              (Path("/opt"), "hfs[0-9]*"),
              (Path("/Applications/Houdini"), "Houdini[0-9]*/Frameworks/Houdini.framework/Versions/Current/Resources")]
    found = [p for base, pattern in places if base.is_dir() for p in base.glob(pattern) if (p / "bin").is_dir()]
    version = lambda p: [int(n) for n in re.findall(r"\d+", str(p))]
    return max(found, key=version, default=Path("houdini-not-found"))


HFS = _find_houdini()


def code_stamp() -> str:
    """Changes whenever the code that runs inside Houdini does."""
    return str(max(p.stat().st_mtime_ns for p in (ROOT / "shotkit").glob("*.py")))


def tool(name: str) -> Path:
    path = HFS / "bin" / (name + (".exe" if os.name == "nt" else ""))
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Set HOUDINI_SHOTS_HFS to your Houdini install folder.")
    return path
