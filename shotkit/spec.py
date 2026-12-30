"""Shot files: TOML describing controls, a node chain with VEX, camera, lights and materials."""
import re
import tomllib

from .config import EXAMPLES, SHOTS

NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
RUN_OVER = {"detail", "points", "prims", "vertices"}
TOP_KEYS = {"title", "description", "frames", "fps", "output", "params", "nodes", "materials", "camera", "lights", "motion_blur",
            "velocity_blur", "prompt", "shaders", "comp"}
NODE_KEYS = {"name", "type", "inputs", "parms", "vex", "over", "material", "line", "before"}
PARAM_KEYS = {"default", "min", "max", "help", "color"}
# Parameters every Houdini object already has.
RESERVED = set("t r s p pr scale xord rord tx ty tz rx ry rz sx sy sz px py pz prx pry prz pre_xform keeppos childcomp "
               "constraints_on constraints_path lookatpath lookupobjpath lookup pathobjpath roll pos uparmtype pathorient "
               "up bank tdisplay display use_dcolor dcolor picking pickscript caching vport_shadeopen vport_displayassubdiv "
               "outputobj visibleobjects label1 label2 label3 label4".split())
CH_REF = re.compile(r"""\bch[a-z0-9]*\(\s*["']\.\./\.\./(\w+)["']""")


class ShotError(ValueError):
    pass


def valid_name(name: str, what="name") -> str:
    if not NAME.fullmatch(name):
        raise ShotError(f"Invalid {what} '{name}': use lowercase letters, digits and _, starting with a letter.")
    return name


def param_type(value) -> str:
    if isinstance(value, bool):
        return "toggle"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list) and len(value) == 3 and all(isinstance(v, (int, float)) for v in value):
        return "vector"
    raise ShotError(f"Unsupported control default {value!r}: use a number, true/false, text or [x, y, z].")


def coerce(name: str, spec: dict, value):
    """Check a new value against a control's type and range."""
    kind = param_type(spec["default"])
    if kind == "float" and isinstance(value, (int, float)) and not isinstance(value, bool):
        value = float(value)
    if kind == "int" and isinstance(value, float) and value.is_integer():
        value = int(value)
    try:
        ok = param_type(value) == kind
    except ShotError:
        ok = False
    if not ok:
        raise ShotError(f"Control '{name}' expects {kind}, got {value!r}.")
    for number in value if kind == "vector" else [value] if kind in ("int", "float") else []:
        if number != number or number < spec.get("min", number) or number > spec.get("max", number):
            raise ShotError(f"Control '{name}'={value} is outside {spec.get('min')}..{spec.get('max')}.")
    return value


def merge_params(spec: dict, overrides: dict) -> dict:
    unknown = set(overrides) - set(spec["params"])
    if unknown:
        raise ShotError(f"Unknown control(s) {sorted(unknown)}. Available: {sorted(spec['params'])}.")
    return {k: coerce(k, p, overrides.get(k, p["default"])) for k, p in spec["params"].items()}


def _keys(table: dict, allowed: set, where: str):
    extra = set(table) - allowed
    if extra:
        raise ShotError(f"{where}: unknown key(s) {sorted(extra)}. Allowed: {sorted(allowed)}.")


def is_language(text: str) -> bool:
    lines = (line.strip() for line in text.splitlines())
    return next((line for line in lines if line and not line.startswith("#")), "").startswith("shot ")


def parse(text: str) -> dict:
    if is_language(text):
        from .lang import compile_shot
        return validate(compile_shot(text))
    try:
        return validate(tomllib.loads(text))
    except tomllib.TOMLDecodeError as error:
        raise ShotError(f"Not a shot. The language starts with: shot \"Title\". As TOML it fails with: {error}") from None


def validate(spec: dict) -> dict:
    _keys(spec, TOP_KEYS, "shot")
    for key, default in (("title", "Untitled"), ("description", ""), ("frames", 96), ("fps", 24), ("params", {}),
                         ("materials", {}), ("lights", []), ("motion_blur", True),
                         ("velocity_blur", False), ("prompt", ""), ("shaders", {}), ("comp", [])):
        spec.setdefault(key, default)
    if not (isinstance(spec["frames"], int) and 1 <= spec["frames"] <= 5000):
        raise ShotError("frames must be a whole number from 1 to 5000.")
    if not spec.get("nodes"):
        raise ShotError("A shot needs at least one [[nodes]] entry.")

    for name, param in spec["params"].items():
        valid_name(name, "control name")
        if name in RESERVED:
            raise ShotError(f"Houdini already uses the name '{name}'. Rename that control.")
        _keys(param, PARAM_KEYS, f"params.{name}")
        if "default" not in param:
            raise ShotError(f"Control '{name}' needs a default.")
        coerce(name, param, param["default"])

    both = set(spec["materials"]) & set(spec["shaders"])
    if both:
        raise ShotError(f"{sorted(both)} is both a material and a shader. Rename one.")
    for name in spec["shaders"]:
        valid_name(name, "shader name")
    for block in [*spec["shaders"].values(), spec["comp"]]:
        for item in block:
            valid_name(item["name"], "node name")
    seen = []
    for node in spec["nodes"]:
        _keys(node, NODE_KEYS, f"node {node.get('name')}")
        valid_name(node.get("name", ""), "node name")
        if node["name"] in seen:
            raise ShotError(f"Two nodes are called '{node['name']}'.")
        if "vex" in node:
            if node.setdefault("type", "attribwrangle") != "attribwrangle":
                raise ShotError(f"Node '{node['name']}': vex only goes on attribwrangle nodes.")
            if node.setdefault("over", "points") not in RUN_OVER:
                raise ShotError(f"Node '{node['name']}': over must be one of {sorted(RUN_OVER)}.")
        if not node.get("type"):
            raise ShotError(f"Node '{node['name']}' needs a type or vex.")
        for source in node.setdefault("inputs", []):
            if source and source not in seen:
                raise ShotError(f"Node '{node['name']}' takes input '{source}', which must be defined above it.")
        if node.get("material") and node["material"] not in {**spec["materials"], **spec["shaders"]}:
            raise ShotError(f"Node '{node['name']}' uses unknown material '{node['material']}'.")
        texts = [node.get("vex", "")] + [v for v in node.setdefault("parms", {}).values() if isinstance(v, str)]
        for ref in {r for t in texts for r in CH_REF.findall(t)}:
            if ref not in spec["params"]:
                raise ShotError(f"Node '{node['name']}' reads control '{ref}', which is not in [params].")
        seen.append(node["name"])
    if spec.setdefault("output", seen[-1]) not in seen:
        raise ShotError(f"output '{spec['output']}' is not one of the nodes.")

    camera = spec.setdefault("camera", {})
    camera.setdefault("focal", 50.0)
    camera.setdefault("fstop", 0.0)
    camera.setdefault("keys", [{"frame": 1, "eye": [0, 1, 6], "target": [0, 0.5, 0]}])
    for key in camera["keys"]:
        if not {"frame", "eye", "target"} <= set(key):
            raise ShotError("Each camera key needs frame, eye and target.")
        if key["eye"] == key["target"]:
            raise ShotError("A camera key's eye and target cannot be the same point.")
    return spec


def files() -> list:
    """The person's shots and the examples. Their own version wins when both have the same name."""
    found = {p.stem: p for folder in (EXAMPLES, SHOTS) for kind in ("*.toml", "*.shot") for p in folder.glob(kind)}
    return sorted(found.values(), key=lambda p: p.stem)


def find(name: str):
    valid_name(name, "shot name")
    return next((p for p in files() if p.stem == name), None)


def load(name: str) -> tuple[dict, str]:
    path = find(name)
    if path is None:
        raise ShotError(f"No shot file '{name}'. Available: {[p.stem for p in files()]}.")
    text = path.read_text(encoding="utf-8")
    return parse(text), text
