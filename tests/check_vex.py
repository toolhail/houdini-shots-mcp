"""Validate every shot file and compile its VEX."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from shotkit import spec, vexcheck
bad = 0
for path in spec.files():
    shot, _ = spec.load(path.stem)
    messages = vexcheck.check_spec(shot)
    print(path.stem, "OK" if not messages else messages)
    bad += bool(messages)
sys.exit(bad)
