"""Needs a Houdini licence. Measures stepping from a fast, spinning emitter: born per frame, per substep, exact."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from shotkit import client
SHOT = '''shot "Emit test" frames 48
control rate = 24000
control sweep = 0
path move { pos = set(sin(t * 9) * 5, 2, cos(t * 7) * 5); rot = set(0, t * 3000, t * 700); }
exact = emit(move, rate=$rate, life=0.5, speed=6, spread=20, axis=[1, 0, 0], radius=0.02, inherit=0.4, drag=0.8,
             ground=0.0, bounce=0.4, birth_steps=$sweep)
'''
MEASURE = '''
import math
geo = hou.node("/obj/emit_test/geo/exact")
hou.setFrame(30)
def grab():
    g = geo.geometry(); f = lambda n: np.frombuffer(g.pointFloatAttribValuesAsString(n), np.float32)
    ids = np.array(g.pointIntAttribValues("id")); age = f("age"); keep = age >= 0
    return ids[keep], age[keep], f("P").reshape(-1, 3)[keep], f("v").reshape(-1, 3)[keep]
ids, age, p, v = grab(); now = hou.time()
order = np.argsort(ids); birth = np.sort(now - age[order])
path = lambda t: np.c_[np.sin(t*9)*5, np.full_like(t, 2), np.cos(t*7)*5]
gap = lambda t: float(np.linalg.norm(np.diff(path(np.unique(np.round(t, 6))), axis=0), axis=1).max())
result = {"alive": len(ids), "unique_ids": len(set(ids.tolist())) == len(ids), "lowest": float(p[:, 1].min()),
          "fps": hou.fps(), "exact_gap_m": gap(birth)}
for sub in (1, 10, 100):
    step = 1 / (hou.fps() * sub); result[f"substeps_{sub}_gap_m"] = gap(np.ceil(birth / step) * step)
# The same particle must be on one smooth path when seen from the next frame.
hou.setFrame(31); ids2, age2, p2, v2 = grab(); where = {i: k for k, i in enumerate(ids2.tolist())}
pairs = [(k, where[i]) for k, i in enumerate(ids.tolist()) if i in where]; a, b = map(list, zip(*pairs))
result["tracked"] = len(pairs)
air = (p[a][:, 1] > .5) & (p2[b][:, 1] > .5) & (v[a][:, 1] * v2[b][:, 1] > 0)
result["path_error_m"] = float(np.linalg.norm(p2[b] - p[a] - (v[a] + v2[b]) / 2 / hou.fps(), axis=1)[air].max())
result["age_error"] = float(abs(age2[b] - age[a] - 1 / hou.fps()).max())
'''
client.call("build", shot_text=SHOT, instance="emit_test", params={}, replace=True)
r = client.call("python", code=MEASURE)["result"]
print(r)
assert r["unique_ids"] and r["lowest"] >= -1e-4 and r["path_error_m"] < 0.01 and r["age_error"] < 1e-3
assert r["exact_gap_m"] < r["substeps_100_gap_m"]
print("emit OK")
