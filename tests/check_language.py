"""No Houdini needed. Bad shots must fail with a message that names the line, and every example must load."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from shotkit import recipes, spec
HEAD = 'shot "x"\na = box()\n'
BAD = {
    HEAD + "shader s {\n    on = standard_surface()\n}": ("Line 4", "yes or no"),
    HEAD + "shader s {\n    look = standard_surface()\n    look = mix()\n}": ("Line 5", "already used"),
    HEAD + "comp {\n    g = glow(pictur)\n}": ("Line 4", "pictur"),
    HEAD + "comp {\n}": ("Line 3", "empty"),
    HEAD + "shader s": ("Line 3", "needs {"),
    HEAD + "material m(rough=1)\nshader m {\n    look = standard_surface()\n}": ("both a material and a shader",),
    HEAD + "comp {\n    g = glow(picture, size=$nope)\n}": ("Line 4", "nope"),
    HEAD + "b = null(a, material=gold)": ("unknown material 'gold'",),
    HEAD + "wobble": ("Line 3", "unknown statement"),
}
bad = 0
for source, wanted in BAD.items():
    try:
        spec.parse(source); message = "no error"
    except spec.ShotError as error:
        message = str(error)
    if not all(w in message for w in wanted):
        bad += 1; print("MISSED", wanted, "got", message)
for path in spec.files():
    shot, _ = spec.load(path.stem)
    if not shot["prompt"]:
        bad += 1; print(path.stem, "has no prompt")
for request, example in {"a glowing sign in the rain": "neon", "smoke behind a fast car": "rocket", "an old metal cup": "mug",
                         "skyscrapers after dark": "city", "red paint splash": "splash", "sparks from a spinning wheel": "comet"}.items():
    found = list(recipes.start(request)["examples"]) + list(recipes.start(request)["other_examples"])[:1]
    if example not in found:
        bad += 1; print(request, "->", found, "without", example)
print("language", "FAILED" if bad else "OK"); sys.exit(bool(bad))
