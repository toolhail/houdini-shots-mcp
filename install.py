"""Let your open Houdini window work with this server: adds one package file to your Houdini preferences.

python install.py            for the newest Houdini found
python install.py --remove   undo
"""
import json
import os
import re
import sys
from pathlib import Path

from shotkit.config import HFS, ROOT

version = re.search(r"(\d+\.\d+)", str(HFS))
if not version:
    sys.exit("No Houdini found. Set HOUDINI_SHOTS_HFS to its install folder.")
version = version[1]
if os.environ.get("HOUDINI_USER_PREF_DIR"):
    prefs = Path(os.environ["HOUDINI_USER_PREF_DIR"].replace("__HVER__", version))
elif sys.platform == "win32":
    prefs = Path.home() / "Documents" / f"houdini{version}"
elif sys.platform == "darwin":
    prefs = Path.home() / "Library" / "Preferences" / "houdini" / version
else:
    prefs = Path.home() / f"houdini{version}"
target = prefs / "packages" / "houdini_shots.json"
if "--remove" in sys.argv:
    target.unlink(missing_ok=True)
    print(f"Removed {target}")
else:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"hpath": (ROOT / "houdini_pkg").as_posix(),
                                  "env": [{"PYTHONPATH": {"method": "append", "value": ROOT.as_posix()}}]}, indent=2))
    print(f"Wrote {target}. Restart Houdini to connect.")
