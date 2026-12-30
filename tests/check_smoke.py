"""Needs a Houdini licence. Measures frame-spaced ripple in a fast smoke trail for different setups."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from shotkit import client, spec
MEASURE = '''
geo = hou.node("/obj/smoke_test/geo/sim")
for f in range(1, 31): hou.setFrame(f); geo.cook()
d = next(p for p in geo.geometry().prims() if p.attribValue("name") == "density")
res = d.resolution(); a = np.array(d.allVoxels(), np.float32).reshape(res[2], res[1], res[0])
box = d.boundingBox(); x = np.linspace(box.minvec()[0], box.maxvec()[0], res[0]); prof = a.sum((0, 1))
keep = (x > -4) & (x < 26); x, prof = x[keep], prof[keep]; prof = prof / prof.mean()
trend = np.polyval(np.polyfit(x, prof, 3), x); wave = prof - trend
step = root_speed / 24
result = {"frame_ripple": round(float(2 * abs(np.mean(wave * np.exp(-2j * np.pi * x / step)))), 3), "thinnest": round(float(prof.min()), 3), "voxels": int(a.size)}
'''
text = spec.load("rocket")[1]
for old, new in (("enable_turbulence=on", "enable_turbulence=off"), ("enable_disturbance=on", "enable_disturbance=off"),
                 ("fit(noise(v@P * 1.3), 0.3, 0.7, 0.35, 1.3)", "1"), ("spread=70", "spread=9")):
    assert old in text, old  # random detail off, so only stepping is measured
    text = text.replace(old, new)
base = {"detail": 0.12}
CASES = {"usual, 1 step": (1, 1, 5.0), "usual, 4 steps": (4, 4, 5.0), "usual, 10 steps": (10, 10, 5.0),
         "exact, 1 step": (0, 1, 5.0), "exact, 2 steps": (0, 2, 5.0), "exact, 4 steps": (0, 4, 5.0),
         "exact, 1 step, exhaust 14": (0, 1, 14.0), "exact, 4 steps, exhaust 14": (0, 4, 14.0)}
for label, (births, steps, exhaust) in CASES.items():
    change = {"birth_steps": births, "steps": steps, "exhaust": exhaust}
    began = time.time()
    client.call("build", shot_text=text, instance="smoke_test", params={**base, **change}, replace=True)
    print(f"{label:28}", client.call("python", code=MEASURE.replace("root_speed", "45"))["result"], f"{time.time()-began:.0f}s", flush=True)
