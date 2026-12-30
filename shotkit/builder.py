"""Builds, tweaks, checks and renders shots. Runs inside Houdini, on its main thread."""
import difflib
import hashlib
import os
import time
from pathlib import Path

import hou
import numpy as np

from . import spec as specs
from .lang import prelude

TAG = "houdini_shots"
OVER = {"detail": "detail", "points": "point", "prims": "primitive", "vertices": "vertex"}
DEFAULT_LIGHTS = [
    {"name": "key", "type": "grid", "pos": [4, 5, 5], "size": [3, 3], "exposure": 6.5, "color": [1.0, 0.93, 0.85]},
    {"name": "rim", "type": "grid", "pos": [-4, 4, -5], "size": [2, 4], "exposure": 4.5, "color": [0.7, 0.82, 1.0]},
    {"name": "sky", "type": "env", "exposure": -2.0, "color": [0.55, 0.65, 0.85]},
]


_changed = False  # hidden Houdini always claims unsaved changes, so keep our own note there


def _unsaved() -> bool:
    return hou.hipFile.hasUnsavedChanges() if hou.isUIAvailable() else _changed


def set_parms(node, values: dict):
    """Set parms by name, suggesting close matches when a name is wrong."""
    for name, value in values.items():
        target = node.parmTuple(name) if isinstance(value, (list, tuple)) else node.parm(name)
        if target is None:
            pool = {p.name() for p in (node.parmTuples() if isinstance(value, (list, tuple)) else node.parms())}
            near = difflib.get_close_matches(name, sorted(pool), 5, 0.4)
            raise specs.ShotError(f"{node.type().name()} '{node.name()}' has no parameter '{name}'. Close names: {near}.")
        try:
            if isinstance(value, (list, tuple)) and any(isinstance(v, str) and v.startswith("=") for v in value):
                if len(value) != len(target):
                    raise TypeError(f"it has {len(target)} numbers")
                for part, item in zip(target, value):  # sliders inside a list
                    if isinstance(item, str) and item.startswith("="):
                        part.setExpression(item[1:], hou.exprLanguage.Hscript)
                    else:
                        part.set(item)
            elif isinstance(value, str) and value.startswith("="):
                target.setExpression(value[1:], hou.exprLanguage.Hscript)
            else:
                target.set(value)
        except (hou.Error, TypeError) as error:
            raise specs.ShotError(f"Could not set {node.name()}.{name} to {value!r}: {error}") from None


def make(parent, kind: str, name: str):
    try:
        return parent.createNode(kind, name)
    except hou.OperationFailed:
        known = parent.childTypeCategory().nodeTypes()
        raise specs.ShotError(f"Unknown node type '{kind}'. Close names: "
                              f"{difflib.get_close_matches(kind, list(known), 6, 0.4)}.") from None


def find(instance: str):
    node = hou.node(f"/obj/{specs.valid_name(instance, 'instance name')}")
    if node is None or node.userData(TAG) is None:
        raise specs.ShotError(f"No shot instance '{instance}' in this scene. Built: "
                              f"{[n.name() for n in hou.node('/obj').children() if n.userData(TAG)]}.")
    return node, specs.parse(node.userData(TAG))


def _add_controls(node, params: dict):
    group = node.parmTemplateGroup()
    folder = hou.FolderParmTemplate("shot_controls", "Shot")
    for name, param in params.items():
        kind, default = specs.param_type(param["default"]), param["default"]
        label, extra = name.replace("_", " ").title(), {"help": param.get("help", "")}
        if kind in ("int", "float"):
            for key in ("min", "max"):
                if key in param:
                    extra[key] = param[key]
            template = hou.IntParmTemplate if kind == "int" else hou.FloatParmTemplate
            folder.addParmTemplate(template(name, label, 1, default_value=(default,), **extra))
        elif kind == "vector":
            if param.get("color"):
                extra.update(look=hou.parmLook.ColorSquare, naming_scheme=hou.parmNamingScheme.RGBA)
            folder.addParmTemplate(hou.FloatParmTemplate(name, label, 3, default_value=tuple(default), **extra))
        elif kind == "toggle":
            folder.addParmTemplate(hou.ToggleParmTemplate(name, label, default_value=default, **extra))
        else:
            folder.addParmTemplate(hou.StringParmTemplate(name, label, 1, default_value=(default,), **extra))
    group.insertBefore(group.entries()[0], folder)
    node.setParmTemplateGroup(group)


def _set_controls(node, values: dict):
    for name, value in values.items():
        set_parms(node, {name: value})


def _materials(root, spec):
    net = root.createNode("matnet", "materials")
    for name, look in spec["materials"].items():
        shader = make(net, "principledshader::2.0", specs.valid_name(name, "material name"))
        values = dict(look)
        if "color" in values:
            values["basecolor"] = values.pop("color")
        if "emission" in values:
            values["emitcolor"] = values.pop("emission")
        values.setdefault("basecolor_usePointColor", 0)
        set_parms(shader, values)
    return net


def _network(net, items, made, prefix=""):
    """Build shader or comp nodes from name = node(...) lines."""
    types = net.childTypeCategory().nodeTypes()
    for item in items:
        try:
            kind = item["type"]
            node = make(net, f"mtlx{kind}" if f"mtlx{kind}" in types else kind, prefix + item["name"])
            made[item["name"]] = node
            names, parms, colour = list(node.inputNames()), dict(item["parms"]), False
            for index, key, source in [*((i, None, s) for i, s in enumerate(item["inputs"])),
                                       *((None, k, s) for k, s in item["links"].items())]:
                if key is not None:
                    if key not in names:
                        raise specs.ShotError(f"{node.type().name()} has no input '{key}'. Inputs: {names[:60]}.")
                    index = names.index(key)
                elif index < len(names):
                    key = names[index]
                name, _, port = source.partition(".")
                other = made[name]
                outputs = list(other.outputNames())
                if port and port not in outputs:
                    raise specs.ShotError(f"'{name}' has no output '{port}'. Outputs: {outputs}.")
                node.setInput(index, other, outputs.index(port) if port else 0)
                if isinstance(other, hou.VopNode) and key != "mix":
                    kinds = other.outputDataTypes()
                    colour |= bool(kinds) and kinds[outputs.index(port) if port else 0] == "color"
            if parms.get("geomprop") == "Cd":  # Karma's name for point colour
                parms.update(geomprop="displayColor")
                parms.setdefault("signature", "color3")
            # MaterialX nodes come in number and colour versions. Pick colour when a colour goes in.
            pick = node.parm("signature")
            if pick is not None and isinstance(node, hou.VopNode):
                wide = lambda k: node.parmTuple(k) is not None and len(node.parmTuple(k)) == 3
                colour |= any(isinstance(v, list) and len(v) == 3 and not wide(k) for k, v in parms.items())
                if "signature" in parms:
                    pick.set(parms.pop("signature"))
                elif colour and any(p.name().endswith("_color3") for p in node.parmTuples()):
                    pick.set("color3")
                sign = pick.evalAsString()
                for key in list(parms):
                    longer = f"{key}_{sign}"
                    if node.parmTuple(longer) is not None:
                        parms[longer] = parms.pop(key)
            set_parms(node, parms)
        except specs.ShotError as error:
            raise specs.ShotError(f"Line {item['line']}: {error}") from None
    return node


def _shaders(net, spec):
    for name, items in spec["shaders"].items():
        made = {}
        _network(net, items, made, f"{name}_")
        surface = [n for n in made.values() if "surface" in n.outputDataTypes() or "surface" in n.type().name()]
        bumps = [n for n in made.values() if n.type().name().startswith("mtlxdisplacement")]
        if not surface:
            raise specs.ShotError(f"Shader '{name}' needs a surface, such as look = standard_surface(base_color=...).")
        whole = net.createNode("mtlxsurfacematerial", name)
        whole.setNamedInput("surfaceshader", surface[-1], 0)
        if bumps:
            whole.setNamedInput("displacementshader", bumps[-1], 0)


def _comp(root, spec):
    if not spec["comp"]:
        return
    net = root.createNode("copnet", "comp")
    for child in net.children():
        child.destroy()
    made = {"picture": net.createNode("file", "picture")}
    set_parms(made["picture"], {"aovs": 1})
    set_parms(made["picture"], {"aov1": "C"})
    last = _network(net, spec["comp"], made)
    write = net.createNode("rop_image", "write")
    set_parms(write, {"coppath": f"../{last.name()}"})
    last.setDisplayFlag(True)
    net.layoutChildren()


def _camera(root, spec):
    view, target, cam = spec["camera"], root.createNode("null", "target"), root.createNode("cam", "cam")
    target.setDisplayFlag(False)
    set_parms(cam, {"focal": float(view["focal"]), "lookatpath": "../target", "resx": 1280, "resy": 720})
    keys = sorted(view["keys"], key=lambda k: k["frame"])
    ease = "ease()" if len(keys) == 2 else "cubic()"
    for node, field in ((cam, "eye"), (target, "target")):
        for axis, parm in enumerate(("tx", "ty", "tz")):
            for key in keys:
                if len(keys) == 1:
                    node.parm(parm).set(key[field][axis])
                    continue
                frame = hou.Keyframe()
                frame.setFrame(key["frame"])
                frame.setValue(key[field][axis])
                frame.setExpression(ease, hou.exprLanguage.Hscript)
                node.parm(parm).setKeyframe(frame)
    if view["fstop"] > 0:
        cam.parm("fstop").set(view["fstop"])
        cam.parm("focus").setExpression('vlength(vtorigin(".", "../target"))', hou.exprLanguage.Hscript)
    return cam


def _kelvin(value: float) -> list:
    """Colour of a glowing body at this temperature, brightest channel at 1 (Tanner Helland's fit, made linear)."""
    t = min(max(value, 1000), 15000) / 100
    red = 255 if t <= 66 else 329.7 * (t - 60) ** -0.1332
    green = 99.47 * np.log(t) - 161.12 if t <= 66 else 288.12 * (t - 60) ** -0.0755
    blue = 255 if t >= 66 else 0 if t <= 19 else 138.52 * np.log(t - 10) - 305.04
    rgb = np.clip([red, green, blue], 0, 255) / 255
    rgb = rgb ** 2.2
    return (rgb / rgb.max()).tolist()


LIGHT_KEYS = {"name", "type", "visible", "pos", "size", "color", "intensity", "exposure", "kelvin", "aim", "map"}


def _lights(root, spec):
    aim = root.createNode("null", "light_aim")
    aim.setDisplayFlag(False)
    first = spec["camera"]["keys"][0]["target"]
    aim.parmTuple("t").set(first)
    for index, light in enumerate(spec["lights"] or DEFAULT_LIGHTS):
        # Lights sit one level higher than geometry nodes, so sliders are one step closer.
        near = lambda v: v.replace("../../", "../") if isinstance(v, str) and v.startswith("=") else v
        light = {k: [near(i) for i in v] if isinstance(v, list) else near(v) for k, v in light.items()}
        name = specs.valid_name(light.get("name", f"light{index + 1}"), "light name")
        if light.get("type", "grid") == "env":
            node = make(root, "envlight", name)
            set_parms(node, {"light_contribprimary": int(light.get("visible", True))})
            if "map" in light:
                set_parms(node, {"env_map": light["map"]})
        else:
            node = make(root, "hlight::2.0", name)
            set_parms(node, {"light_type": light.get("type", "grid"), "t": light.get("pos", [4, 5, 5]),
                             "lookatpath": "../light_aim"})
            if "aim" in light:
                own = root.createNode("null", f"{name}_aim")
                own.setDisplayFlag(False)
                own.parmTuple("t").set(light["aim"])
                node.parm("lookatpath").set(f"../{own.name()}")
            if "map" in light:
                set_parms(node, {"light_texture": light["map"]})
            if "size" in light:
                set_parms(node, {"areasize": light["size"]})
        set_parms(node, {"light_color": light.get("color") or (_kelvin(light["kelvin"]) if "kelvin" in light else [1, 1, 1]),
                         "light_intensity": light.get("intensity", 1),
                         "light_exposure": light.get("exposure", 0)})
        set_parms(node, {k: v for k, v in light.items() if k not in LIGHT_KEYS})


def build(shot_text: str, instance: str, params: dict, replace: bool = False):
    global _changed
    _changed = True
    spec = specs.parse(shot_text)
    values = specs.merge_params(spec, params)
    specs.valid_name(instance, "instance name")
    existing = hou.node(f"/obj/{instance}")
    if existing is not None:
        if existing.userData(TAG) is None:
            raise specs.ShotError(f"/obj/{instance} exists and was not made by this tool. Pick another instance name.")
        if not replace:
            raise specs.ShotError(f"/obj/{instance} already exists. Pass replace=true to rebuild it, or pick another name.")
    with hou.undos.group(f"Build shot {instance}"):
        # Build under a temporary name so a failed rebuild leaves the old shot alone.
        root = hou.node("/obj").createNode("subnet", f"{instance}__new", run_init_scripts=False)
        try:
            clash = [name for name in spec["params"] if root.parmTuple(name)]
            if clash:
                raise specs.ShotError(f"Houdini already uses the control name(s) {clash}. Rename them.")
            _add_controls(root, spec["params"])
            _set_controls(root, values)
            _shaders(_materials(root, spec), spec)
            geo = root.createNode("geo", "geo")
            for child in geo.children():
                child.destroy()
            looks = [*spec["materials"], *spec["shaders"]]
            if looks:
                geo.parm("shop_materialpath").set(f"../materials/{looks[0]}")
            made = {}
            for item in spec["nodes"]:
                node = make(geo, item["type"], item["name"])
                if item["type"].startswith("copytopoints") and not node.evalParm("targetattribs"):
                    # Without a window Houdini leaves this list empty, which drops the points' colour.
                    node.parm("targetattribs").set(1)
                    set_parms(node, {"applyattribs1": "*,^v,^Alpha,^N,^up,^pscale,^scale,^orient,^rot,^pivot,^trans,^transform"})
                for index, source in enumerate(item["inputs"]):
                    if source:
                        node.setInput(index, made[source])
                if "vex" in item:
                    set_parms(node, {"class": OVER[item["over"]], "snippet": prelude(item.get("before", "") + item["vex"]) + item.get("before", "") + item["vex"].strip("\n")})
                set_parms(node, item["parms"])
                if item.get("material"):
                    assign = geo.createNode("attribwrangle", f"{item['name']}_material")
                    assign.setInput(0, node)
                    path = f'opfullpath("../../materials/{item["material"]}")'
                    set_parms(assign, {"class": "primitive", "snippet": f"s@shop_materialpath = {path};"})
                    node = assign
                made[item["name"]] = node
            out = made[spec["output"]]
            out.setDisplayFlag(True)
            out.setRenderFlag(True)
            _camera(root, spec)
            _lights(root, spec)
            _comp(root, spec)
            geo.layoutChildren()
            root.layoutChildren()
            root.setUserData(TAG, shot_text)
        except Exception:
            root.destroy()
            raise
        if existing is not None:
            existing.destroy()
        root.setName(instance)
        hou.setFps(spec["fps"])
        hou.playbar.setFrameRange(1, spec["frames"])
        hou.playbar.setPlaybackRange(1, spec["frames"])
        hou.setFrame(1)
    return {"instance": instance, "path": root.path(), "camera": f"{root.path()}/cam", "frames": spec["frames"],
            "fps": spec["fps"], "controls": values, "problems": _errors(root)}


def _errors(root) -> list:
    geo = root.node("geo")
    try:
        geo.displayNode().cook(force=True)
    except hou.OperationFailed:
        pass
    found = []
    for node in geo.children():
        found += [f"{node.name()}: {m.strip()}" for m in node.errors()]
        found += [f"{node.name()} (warning): {m.strip()}" for m in node.warnings()
                  if "mis-match of attributes" not in m]  # merging unlike pieces is normal here
    return found


def tweak(instance: str, params: dict):
    global _changed
    _changed = True
    root, spec = find(instance)
    unknown = set(params) - set(spec["params"])
    if unknown:
        raise specs.ShotError(f"Unknown control(s) {sorted(unknown)}. Available: {sorted(spec['params'])}.")
    with hou.undos.group(f"Tweak shot {instance}"):
        _set_controls(root, {k: specs.coerce(k, spec["params"][k], v) for k, v in params.items()})
    return {"instance": instance, "controls": _values(root, spec), "problems": _errors(root)}


def _values(root, spec):
    result = {}
    for name, param in spec["params"].items():
        value = root.parmTuple(name).eval()
        kind = specs.param_type(param["default"])
        result[name] = list(value) if kind == "vector" else bool(value[0]) if kind == "toggle" else value[0]
    return result


def scene():
    shots = [n for n in hou.node("/obj").children() if n.userData(TAG)]
    return {"houdini": hou.applicationVersionString(), "licence": hou.licenseCategory().name(),
            "interface": hou.isUIAvailable(), "hip": hou.hipFile.path(), "unsaved": _unsaved(),
            "fps": hou.fps(), "shots": [{"instance": n.name(), "controls": _values(n, specs.parse(n.userData(TAG)))} for n in shots]}


def _positions(root):
    geo = root.node("geo").displayNode().geometry()
    points = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    # A volume is one point, so stand in for it with a grid across its box, plus its voxel count to notice changes.
    for prim in (p for p in geo.prims() if isinstance(p, (hou.VDB, hou.Volume))) if geo.containsPrimType("VDB") \
            or geo.containsPrimType("Volume") else ():
        box = prim.boundingBox()
        grid = np.stack(np.meshgrid(*[np.linspace(0, 1, 5)] * 3), -1).reshape(-1, 3)
        points = np.r_[points, (np.array(box.minvec()) + grid * np.array(box.sizevec())).astype(np.float32)]
    return points


def _in_view(cam, points):
    inverse = np.array(cam.worldTransform().inverted().asTuple()).reshape(4, 4)
    local = np.c_[points, np.ones(len(points))] @ inverse
    depth = -local[:, 2]
    half_x = cam.evalParm("aperture") / cam.evalParm("focal") / 2
    half_y = half_x * cam.evalParm("resy") / cam.evalParm("resx")
    front = depth > 0.001
    return front & (abs(local[:, 0]) <= depth * half_x) & (abs(local[:, 1]) <= depth * half_y)


def check(instance: str, frames: list | None = None, budget: float = 40.0):
    """Cook sampled frames and report broken geometry, bad framing and history-dependent results."""
    root, spec = find(instance)
    last, start = spec["frames"], hou.frame()
    frames = frames or sorted({round(1 + (last - 1) * i / 8) for i in range(9)})
    rows, problems, hashes, began = [], _errors(root), {}, time.time()
    try:
        for frame in frames:
            if time.time() - began > budget:
                problems.append(f"Stopped before frame {frame}: the shot cooks slowly. Check fewer frames.")
                break
            hou.setFrame(frame)
            clock = time.time()
            try:
                points = _positions(root)
            except hou.Error as error:
                problems.append(f"Frame {frame}: {error}")
                continue
            row = {"frame": frame, "points": len(points), "cook_seconds": round(time.time() - clock, 2)}
            hashes[frame] = hashlib.md5(points.tobytes()).hexdigest()
            if not len(points):
                problems.append(f"Frame {frame}: no geometry.")
            elif not np.isfinite(points).all():
                problems.append(f"Frame {frame}: positions contain NaN or infinity.")
            else:
                visible = float(_in_view(root.node("cam"), points).mean())
                row.update(in_view_percent=round(visible * 100), min=np.round(points.min(0), 2).tolist(),
                           max=np.round(points.max(0), 2).tolist())
                if visible < 0.05:
                    problems.append(f"Frame {frame}: only {visible:.0%} of points are in the camera's view.")
            rows.append(row)
        if len(hashes) > 1 and time.time() - began < budget:
            middle = list(hashes)[len(hashes) // 2]
            hou.setFrame(middle)
            if hashlib.md5(_positions(root).tobytes()).hexdigest() != hashes[middle]:
                problems.append(f"Frame {middle} changes depending on which frame was cooked before it.")
    finally:
        hou.setFrame(start)
    return {"instance": instance, "clean": not problems, "problems": problems, "frames": rows}


def render_frame(instance: str, frame: int, path: str, width: int, height: int, engine: str, samples: int):
    """Render one frame to an image file."""
    root, spec = find(instance)
    cam, out, start = root.node("cam"), hou.node("/out"), hou.frame()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    comp = root.node("comp")
    raw = str(Path(path).with_name(Path(path).stem + "_raw.exr")) if comp else path
    if comp and os.path.exists(raw):
        os.remove(raw)
    picture, scope = raw.replace("\\", "/"), f"{root.path()}/*"
    rop = None
    began = time.time()
    try:
        if engine == "preview":
            rop = out.node("houdini_shots_preview") or make(out, "opengl", "houdini_shots_preview")
            set_parms(rop, {"camera": cam.path(), "tres": 1, "res": [width, height], "picture": picture, "vobjects": scope})
        elif engine in ("karma_cpu", "karma_xpu"):
            rop = make(out, "karma", "shot_render_tmp")
            set_parms(rop, {"camera": cam.path(), "engine": engine[6:], "picture": picture, "resolution": [width, height],
                            "candobjects": scope, "candlights": scope, "pathtracedsamples": samples,
                            "enabledof": int(cam.evalParm("fstop") > 0), "enablemblur": int(spec["motion_blur"]), "soho_foreground": 1})
            if spec["velocity_blur"]:
                rop.parm("vblur").set("Velocity Blur")
        else:
            raise specs.ShotError("engine must be preview, karma_cpu or karma_xpu.")
        rop.render(frame_range=(frame, frame, 1), verbose=False)
        problems = list(rop.errors())
        if comp and os.path.exists(raw):
            hou.setFrame(frame)
            set_parms(comp.node("picture"), {"filename": picture})
            comp.node("picture").parm("reload").pressButton()
            write = comp.node("write")
            set_parms(write, {"copoutput": path.replace("\\", "/"), "trange": 0})
            write.parm("execute").pressButton()
            problems += [f"comp {n.name()}: {e}" for n in comp.children() for e in n.errors()]
    except hou.Error as error:
        problems = [str(error)]
    finally:
        if rop is not None and engine != "preview":  # deleting an OpenGL node crashes hidden Houdini
            rop.destroy()
        hou.setFrame(start)
    if not os.path.exists(path):
        raise specs.ShotError(f"Frame {frame} did not render. {' '.join(problems) or 'Houdini reported no reason.'}")
    try:  # leave out the lower half, where Apprentice puts its watermark
        pixels = np.array(hou.loadImageDataFromFile(path.replace("\\", "/")), dtype=np.float32)
        wide, high = hou.imageResolution(path.replace("\\", "/"))
        pixels = pixels.reshape(high, wide, -1)[..., :3]
        if max(pixels[:high // 2].max(), 0) < 0.03 or max(pixels[high // 2:].max(), 0) < 0.03:
            problems.append("At least half of the picture is black. Check lights, materials and camera.")
    except (hou.Error, ValueError):
        pass
    return {"frame": frame, "path": path, "seconds": round(time.time() - began, 1), "problems": problems}


def save(path: str):
    global _changed
    target = Path(path)
    if not target.is_absolute() or not target.suffix.startswith(".hip"):
        raise specs.ShotError("Give a full path ending in .hip, .hiplc or .hipnc.")
    if target.exists() and Path(hou.hipFile.path()) != target:
        raise specs.ShotError(f"{target} already exists and is a different scene. Pick another name.")
    hou.hipFile.save(str(target).replace("\\", "/"))
    _changed = False
    return {"saved": hou.hipFile.path()}


CONTEXTS = {"sop": hou.sopNodeTypeCategory, "obj": hou.objNodeTypeCategory, "dop": hou.dopNodeTypeCategory,
            "vop": hou.vopNodeTypeCategory, "lop": hou.lopNodeTypeCategory, "rop": hou.ropNodeTypeCategory,
            "cop": hou.copNodeTypeCategory, "chop": hou.chopNodeTypeCategory, "top": hou.topNodeTypeCategory}


def node_help(kind: str, context: str = "sop", search: str = ""):
    """Find node types, or list one type's inputs and settings with defaults and menu choices."""
    types = CONTEXTS[context]().nodeTypes()
    try:  # a bare name means the version Houdini itself would create
        node_type = hou.preferredNodeType(f"{CONTEXTS[context]().name()}/{kind}")
    except hou.Error:
        node_type = None
    node_type = node_type or types.get(kind) or types.get(f"mtlx{kind}") or next((types[n] for n in sorted(types, reverse=True) if n.split("::")[0] == kind), None)
    if node_type is None:
        words = kind.lower().split()
        found = [n for n, t in types.items() if all(w in f"{n} {t.description()}".lower() for w in words)]
        return {"matches": found[:60] or difflib.get_close_matches(kind, list(types), 10, 0.4)}
    settings = {}
    templates = list(node_type.parmTemplateGroup().entriesWithoutFolders())
    for template in templates:  # grows while looping: repeating rows hold more settings, with # for the row number
        if isinstance(template, hou.FolderParmTemplate):
            templates.extend(template.parmTemplates())
        if isinstance(template, (hou.SeparatorParmTemplate, hou.LabelParmTemplate)):
            continue
        if search and search.lower() not in f"{template.name()} {template.label()}".lower():
            continue
        entry = {"label": template.label()}
        try:
            default = template.defaultValue()
            entry["default"] = default if not isinstance(default, tuple) else default[0] if len(default) == 1 else list(default)
        except AttributeError:
            pass
        try:
            if template.menuItems():
                entry["choices"] = list(template.menuItems())[:25]
        except AttributeError:
            pass
        settings[template.name()] = entry
    names = list(settings)
    return {"type": node_type.name(), "label": node_type.description(), "max_inputs": node_type.maxNumInputs(),
            "settings": {n: settings[n] for n in names[:120]},
            **({"more": names[120:], "note": "Use search to see these."} if len(names) > 120 else {})}


def open_scene(path: str, discard: bool = False):
    global _changed
    if _unsaved() and hou.node("/obj").children() and not discard:
        raise specs.ShotError("The open scene has unsaved changes. Save it first, or pass discard=true to lose them.")
    if not Path(path).is_file():
        raise specs.ShotError(f"No scene at {path}.")
    warnings = ""
    try:
        hou.hipFile.load(path.replace("\\", "/"), suppress_save_prompt=True)
    except hou.LoadWarning as warning:
        warnings = str(warning)
    _changed = False
    return {**scene(), "warnings": warnings, "top_level": [f"{n.path()} ({n.type().name()})" for n in hou.node("/obj").children()]}


def inspect(path: str, depth: int = 1):
    """Describe a node: changed settings, connections, geometry, problems and children."""
    node = hou.node(path)
    if node is None:
        raise specs.ShotError(f"No node at {path}.")

    def describe(item, level):
        changed = {}
        for parm in item.parms():
            if len(changed) < 60 and not parm.isAtDefault():
                try:
                    changed[parm.name()] = (parm.expression() if parm.keyframes() else str(parm.eval()))[:1500]
                except hou.Error:
                    pass
        info = {"type": item.type().name(), "inputs": [n.path() if n else None for n in item.inputs()], "changed": changed}
        if item.errors() or item.warnings():
            info["problems"] = [*item.errors(), *item.warnings()]
        if level and item.children() and not item.isLockedHDA():
            info["children"] = {n.name(): describe(n, level - 1) for n in item.children()[:80]}
        return info
    result = describe(node, max(0, min(depth, 3)))
    if isinstance(node, hou.SopNode):
        geo = node.geometry()
        if geo:
            box = geo.boundingBox()
            result["geometry"] = {"points": geo.intrinsicValue("pointcount"), "prims": geo.intrinsicValue("primitivecount"),
                                  "min": list(box.minvec()), "max": list(box.maxvec()),
                                  "attributes": {k: [f"{a.name()} {a.dataType().name()}{a.size()}" for a in f()] for k, f in
                                                 (("point", geo.pointAttribs), ("vertex", geo.vertexAttribs),
                                                  ("prim", geo.primAttribs), ("detail", geo.globalAttribs))}}
    return result


def python(code: str):
    """Run Python in Houdini. Put anything to return in a variable called result."""
    global _changed
    _changed = True
    import contextlib
    import io
    if os.environ.get("HOUDINI_SHOTS_PYTHON", "1") == "0":
        raise specs.ShotError("Python is turned off here (HOUDINI_SHOTS_PYTHON=0).")
    space, printed = {"hou": hou, "np": np, "result": None}, io.StringIO()
    import traceback
    try:
        with contextlib.redirect_stdout(printed), hou.undos.group("Agent Python"):
            exec(compile(code, "agent", "exec"), space)
    except Exception:
        raise specs.ShotError(traceback.format_exc(limit=-3)) from None
    result = space["result"]
    try:
        import json
        json.dumps(result)
    except (TypeError, ValueError):
        result = repr(result)
    return {"result": result, "printed": printed.getvalue()[-20000:]}


COMMANDS = {f.__name__: f for f in (build, tweak, scene, check, render_frame, save, node_help, open_scene, inspect, python)}
