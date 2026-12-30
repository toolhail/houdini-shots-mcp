"""Paths shared by the MCP server and by the code running inside Houdini."""
import hashlib
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "shots"
GUIDE = ROOT / "guide"
# Work and run files stay out of the program folder, which an update may replace.
_out = os.environ.get("HOUDINI_SHOTS_OUT", "")
OUT = Path(_out) if _out and not _out.startswith("${") else Path.home() / "Houdini Shots"
SHOTS = OUT / "shots"
RENDERS = OUT / "renders"
RUN = Path.home() / ".houdini_shots"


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
    return hashlib.sha256(b"".join(p.read_bytes() for p in sorted((ROOT / "shotkit").glob("*.py")))).hexdigest()


def tool(name: str) -> Path:
    path = HFS / "bin" / (name + (".exe" if os.name == "nt" else ""))
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Set HOUDINI_SHOTS_HFS to your Houdini install folder.")
    return path
