"""Every example in the guide must compile. With --build it is also built and checked in Houdini."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from shotkit import client, spec, vexcheck
from shotkit.config import GUIDE, RENDERS
bad = 0
for page in sorted(GUIDE.glob("*.md")):
    for source in re.findall(r"```shot\n(.*?)```", page.read_text(encoding="utf-8"), re.S):
        problems = list(vexcheck.check_spec(spec.parse(source)).items())
        if "--build" in sys.argv:
            name = f"guide_{page.stem}"
            try:
                client.call("build", shot_text=source, instance=name, params={}, replace=True)
                problems += client.call("check", instance=name, frames=[1, 20])["problems"]
                problems += client.call("render_frame", instance=name, frame=20, path=str(RENDERS / "tests" / f"{name}.png"),
                                        width=400, height=226, engine="karma_cpu", samples=16)["problems"]
            except client.HoudiniError as error:
                problems.append(str(error))
        bad += bool(problems); print(page.stem, problems or "OK")
sys.exit(bad)
