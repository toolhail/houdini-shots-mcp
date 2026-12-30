"""Needs a Houdini licence. Builds, checks and previews shots: python tests/check_houdini.py [shot ...]"""
import os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from shotkit import client, spec
from shotkit.config import RENDERS, SHOTS
bad = 0
for name in sys.argv[1:] or [p.stem for p in spec.files()]:
    began, instance = time.time(), f"test_{name}"
    try:
        shot, text = spec.load(name)
        client.call("build", shot_text=text, instance=instance, params={}, replace=True)
        result = client.call("check", instance=instance, frames=[1, shot["frames"] // 2, shot["frames"]])
        for engine in os.environ.get("ENGINES", "preview karma_cpu").split():
            client.call("render_frame", instance=instance, frame=shot["frames"] // 2, width=480, height=270, samples=8,
                        engine=engine, path=str(RENDERS / "tests" / f"{name}_{engine}.png"))
        bad += not result["clean"]
        print(name, "OK" if result["clean"] else result["problems"], f"{time.time() - began:.0f}s", flush=True)
    except client.HoudiniError as error:
        bad += 1
        print(name, "FAILED", error, flush=True)
        if "no licence" in str(error): break
sys.exit(bad)
