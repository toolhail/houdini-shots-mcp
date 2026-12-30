"""Checks that need no Houdini licence: validation, VEX errors, and the bridge with stand-in commands."""
import json, socket, sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from shotkit import bridge, client, spec, vexcheck
import tempfile
RUN = Path(tempfile.mkdtemp())
bridge.RUN = client.RUN = RUN  # never touch a live Houdini

def fails(fn, *a, has=""):
    try: fn(*a)
    except Exception as e:
        assert has in str(e), f"wrong message: {e}"; return
    raise AssertionError(f"should have failed: {a}")

assert vexcheck.check("v@P += nosuch(@Time);"), "unknown function missed"
assert vexcheck.check("float a = 1"), "syntax error missed"
assert vexcheck.check("@P.y = undefined_name;"), "undefined variable missed"
assert vexcheck.check('v@P.y += f@amp; i[]@ids = {1,2}; 4@m = ident(); s@name = "a@b.c"; // @x\ni@group_top = 1; v@opinput1_P;') == []
base = '[params]\nn = {default=5, min=1, max=9}\n[[nodes]]\nname="a"\ntype="box"\n'
good = spec.parse(base)
assert spec.merge_params(good, {"n": 7}) == {"n": 7}
for bad in ({"n": 99}, {"n": "x"}, {"n": True}, {"zz": 1}): fails(spec.merge_params, good, bad)
fails(spec.parse, base + 'inputs=["ghost"]', has="ghost")
fails(spec.parse, base + "parms={size=\"=ch('../../nope')\"}", has="nope")
fails(spec.parse, base + 'typo=1', has="typo")
fails(spec.load, "../server", has="Invalid")

assert client.connected() is None, "a Houdini is already connected; close it to run this test"
def boom(): raise spec.ShotError("boom")
threading.Thread(target=bridge.run_headless, args=({"add": lambda a, b: a + b, "boom": boom,
    "slow": lambda: time.sleep(2)}, 1), daemon=True).start()
while not client.connected(): time.sleep(0.05)
assert client.call("add", a=2, b=3) == 5
fails(client.call, "boom", has="boom"); fails(client.call, "os_system", has="Unknown command")
port = json.loads((RUN / "headless.json").read_text())["port"]
with socket.create_connection(("127.0.0.1", port), 2) as s:
    s.sendall(b'{"token":"wrong","command":"add","args":{"a":1,"b":1}}\n'); assert s.recv(99) == b"", "bad token accepted"
fails(lambda: client.call("slow", timeout=0.5), has="within")
end = time.time() + 8
while client.connected() and time.time() < end: time.sleep(0.2)
assert client.connected() is None, "idle worker did not quit"
print("core OK")
