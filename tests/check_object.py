"""Needs a Houdini licence. Emits from an animated scene object and checks births against its real transform."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from shotkit import client
MAKE = '''
old = hou.node("/obj/test_mover")
if old: old.destroy()
n = hou.node("/obj").createNode("null", "test_mover")
for parm, text in {"tx": "sin($T*9*57.29577951)*5", "ty": "2+$T", "tz": "cos($T*7*57.29577951)*4", "rz": "$T*1500"}.items():
    n.parm(parm).setExpression(text, hou.exprLanguage.Hscript)
'''
SHOT = '''shot "Object" frames 48
control follow = 0 0..1
bits = emit(object="/obj/test_mover", rate=5000, life=0.5, speed=0, spread=0, radius=0, inherit=0, gravity=0, drag=0, local=$follow)
camera 1 eye=[0, 3, 20] look=[0, 2, 0]
'''
MEASURE = '''
hou.setFrame(37); now = hou.time()
g = hou.node("/obj/object_test/geo/bits").geometry()
P = np.array(g.pointFloatAttribValues("P")).reshape(-1, 3); age = np.array(g.pointFloatAttribValues("age"))
born = now - age[age >= 0]; P = P[age >= 0]
where = lambda t: np.stack([np.sin(t*9)*5, 2+t, np.cos(t*7)*4], -1)
want = where(born) - (where(np.array([now])) if FOLLOW else 0)
result = {"particles": len(P), "worst_error_m": round(float(np.abs(P - want).max()), 4)}
'''
client.call("python", code=MAKE)
bad = 0
for follow in (0, 1):
    client.call("build", shot_text=SHOT, instance="object_test", params={"follow": follow}, replace=True)
    r = client.call("python", code=MEASURE.replace("FOLLOW", str(follow)))["result"]
    print("follow position" if follow else "world", r); bad += r["particles"] < 2000 or r["worst_error_m"] > 0.01
client.call("python", code='hou.node("/obj/object_test").destroy(); hou.node("/obj/test_mover").destroy()')
print("object", "FAILED" if bad else "OK"); sys.exit(bad)
