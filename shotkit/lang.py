"""Shot language: a short text form that compiles to the same description as a TOML shot file.

    shot "Comet" frames 96
    control rate = 200000 1..5000000 "Sparks per second"
    path fly { pos = set(sin(t * 5) * 3, 1.5, cos(t * 5) * 3);  rot = set(0, t * 720, 0); }
    sparks = emit(fly, rate=$rate, life=1.5, speed=3, ground=0, material=glow)
    material glow(color=[1, .4, .1])
    camera 1 eye=[0, 2, 9] look=[0, 1, 0]
"""
import re

from .config import ROOT
from .spec import CH_REF, ShotError, param_type

TOKEN = re.compile(r'''\s*(?:(?P<text>"(?:\\.|[^"\\\n])*")|(?P<num>-?(?:\d+\.(?!\.)\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)'''
                   r'''|(?P<range>\.\.)|(?P<ref>\$[a-z]\w*)|(?P<word>[A-Za-z_]\w*(?:::\d+(?:\.\d+)?|\.[A-Za-z]\w*)?)|(?P<sym>[()\[\]{},=*+/-]))''')
OVER = {"points": "points", "prims": "prims", "detail": "detail", "vertices": "vertices"}
CH = {"int": "chi", "float": "chf", "toggle": "chi", "vector": "chv", "string": "chs"}


class Ref(str):
    """A control, or arithmetic on controls, used as a node setting."""


class Line:
    def __init__(self, text, number):
        self.text, self.number, self.at, self.items = text, number, 0, []
        position = 0
        while position < len(text.rstrip()):
            match = TOKEN.match(text, position)
            if not match:
                self.fail(f"unexpected '{text[position:].strip()[:12]}'")
            self.items.append((match.lastgroup, match[match.lastgroup]))
            position = match.end()

    def fail(self, message):
        raise ShotError(f"Line {self.number}: {message}\n  {self.text.strip()[:140]}")

    def peek(self, step=0):
        return self.items[self.at + step] if self.at + step < len(self.items) else (None, None)

    def take(self, kind=None, value=None):
        got = self.peek()
        if got[0] is None or (kind and got[0] != kind) or (value and got[1] != value):
            self.fail(f"expected {value or kind}, found {got[1] or 'the end of the line'}")
        self.at += 1
        return got[1]

    def done(self):
        if self.peek()[0]:
            self.fail(f"did not expect '{self.peek()[1]}' here")


def number(text):
    return float(text) if re.search(r"[.eE]", text) else int(text)


class Compiler:
    def __init__(self, source):
        self.spec = {"params": {}, "nodes": [], "materials": {}, "shaders": {}, "comp": [], "lights": [], "camera": {"keys": []}}
        self.paths, self.source = {}, source
        for number_, text, body, self.body_line in self.statements(source):
            self.statement(Line(text, number_), body)
        if not self.spec["camera"]["keys"]:
            del self.spec["camera"]["keys"]
        for key in ("materials", "shaders", "comp", "lights"):
            if not self.spec[key]:
                del self.spec[key]

    # Splitting -------------------------------------------------------------------------------------------------
    @staticmethod
    def statements(source):
        """Yield (line number, text, code block). Statements may span lines inside brackets."""
        at, line, size = 0, 1, len(source)
        while at < size:
            text, begin, depth, body, opened = "", line, 0, None, 0
            while at < size:
                char = source[at]
                if char == '"':
                    end = at + 1
                    while end < size and source[end] not in '"\n':
                        end += 2 if source[end] == "\\" else 1
                    text += source[at:end + 1]
                    at = end + 1
                    continue
                if char == "#":
                    while at < size and source[at] != "\n":
                        at += 1
                    continue
                if char == "{":
                    opened = line
                    body, at, line = Compiler.block(source, at, line)
                    break
                if char == "\n":
                    line += 1
                    at += 1
                    if depth <= 0:
                        break
                    text += " "
                    continue
                if not text.strip():
                    begin = line
                depth += (char in "([") - (char in ")]")
                text += char
                at += 1
            if text.strip() or body is not None:
                yield begin, text, body, opened

    @staticmethod
    def block(source, at, line):
        begin, depth, first = at + 1, 0, line
        skip = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)
        while at < len(source):
            match = skip.match(source, at)
            if match:
                line += match[0].count("\n")
                at = match.end()
                continue
            depth += (source[at] == "{") - (source[at] == "}")
            line += source[at] == "\n"
            at += 1
            if depth == 0:
                return source[begin:at - 1], at, line
        raise ShotError(f"Line {first}: this {{ is never closed.")

    # Values ----------------------------------------------------------------------------------------------------
    def value(self, line):
        """A number, text, word, list, or arithmetic that uses controls."""
        if line.peek() == ("sym", "["):
            line.take()
            items = []
            while line.peek() != ("sym", "]"):
                items.append(self.value(line))
                if line.peek() == ("sym", ","):
                    line.take()
            line.take()
            return items
        parts, live = [], False
        while True:
            kind, text = line.peek()
            if kind == "ref":
                self.control(line, text[1:])
                parts.append(f"ch('../../{text[1:]}')")
                live = True
            elif kind == "num":
                parts.append(text)
            elif kind == "sym" and text == "(":
                line.take()
                inner = self.value(line)
                line.take("sym", ")")
                parts.append(f"({inner[1:] if isinstance(inner, Ref) else inner})")
                live = live or isinstance(inner, Ref)
                line.at -= 1
            elif kind in ("text", "word") and not parts:
                line.take()
                return (text[1:-1].replace('\\"', '"').replace("\\\\", "\\") if kind == "text"
                        else {"on": 1, "off": 0, "true": 1, "false": 0}.get(text, text))
            else:
                line.fail(f"expected a value, found {text or 'the end of the line'}")
            line.take()
            kind, text = line.peek()
            if kind == "sym" and text in "+-*/":
                parts.append(line.take())
            elif kind == "num" and text.startswith("-"):  # "a -1" read as a minus sign
                parts.append("+")
            else:
                break
        if live:
            only = re.fullmatch(r"ch\('\.\./\.\./(\w+)'\)", parts[0]) if len(parts) == 1 else None
            if only and param_type(self.spec["params"][only[1]]["default"]) == "string":
                return f"`chs('../../{only[1]}')`"
            return Ref("=" + "".join(parts))
        if len(parts) == 1 and not parts[0].startswith("("):
            return number(parts[0])
        return eval("".join(parts), {"__builtins__": {}})  # only digits, brackets and + - * / reach here

    def control(self, line, name):
        if name not in self.spec["params"]:
            line.fail(f"there is no control '{name}' above this line")
        return self.spec["params"][name]

    def arguments(self, line):
        """(a, b, key=value, ...)"""
        inputs, options = [], {}
        line.take("sym", "(")
        while line.peek() != ("sym", ")"):
            if line.peek()[0] == "word" and line.peek(1) == ("sym", "="):
                key = line.take()
                line.take()
                options[key] = self.value(line)
            else:
                inputs.append(line.take("word"))
            if line.peek() == ("sym", ","):
                line.take()
            elif line.peek() != ("sym", ")"):
                line.fail("expected , or )")
        line.take()
        return inputs, options

    def vex(self, line, code):
        """Swap $control for a channel read, leaving comments and text alone."""
        def swap(match):
            if match[1] is None:
                return match[0]
            kind = param_type(self.control(line, match[1])["default"])
            return f'{CH[kind]}("../../{match[1]}")'
        return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\$([a-z]\w*)', swap, code, flags=re.S)

    def paths_used(self, code):
        return "".join(text for name, text in self.paths.items() if re.search(rf"\bpath_{name}\s*\(", code))

    # Statements ------------------------------------------------------------------------------------------------
    def statement(self, line, body):
        word = line.take("word")
        if line.peek() == ("sym", "="):
            line.take()
            return self.node(line, word, body)
        handler = getattr(self, f"do_{word}", None)
        if handler is None:
            line.fail(f"unknown statement '{word}'. Use shot, prompt, about, control, path, material, shader, light, camera, comp, show, "
                      "or name = node(...)")
        blocks = ("path", "shader", "comp")
        if body is not None and word not in blocks:
            line.fail("a { } block does not belong here")
        handler(line, body) if word in blocks else handler(line)
        line.done()

    def do_shot(self, line):
        self.spec["title"] = line.take("text")[1:-1]
        while line.peek()[0]:
            key = line.take("word")
            if key == "blur":
                self.spec["motion_blur"] = bool(self.value(line))
            elif key in ("frames", "fps"):
                self.spec[key] = number(line.take("num"))
            else:
                line.fail(f"unknown setting '{key}'. Use frames, fps or blur")

    def do_prompt(self, line):
        self.spec["prompt"] = line.take("text")[1:-1]

    def do_shader(self, line, body):
        name = line.take("word")
        if body is None:
            line.fail("a shader needs { name = node(...) } lines")
        self.spec["shaders"][name] = self.network(line, body, self.body_line, [])

    def do_comp(self, line, body):
        if body is None:
            line.fail("comp needs { name = node(...) } lines")
        self.spec["comp"] = self.network(line, body, self.body_line, ["picture"])

    def network(self, outer, body, first, known):
        """Lines of name = node(input, setting=value, input=other_node), for shaders and comps."""
        items, known = [], list(known)
        for number_, text, code, _ in self.statements(body):
            line = Line(text, first + number_ - 1)
            if code is not None:
                line.fail("no { } block fits here")
            name = line.take("word")
            line.take("sym", "=")
            kind = line.take("word")
            inputs, options = self.arguments(line)
            line.done()
            if name in ("on", "off", "true", "false"):
                line.fail(f"'{name}' means yes or no here. Pick another name")
            if name in known:
                line.fail(f"'{name}' is already used in this block")
            for source in inputs:
                if source.split(".")[0] not in known:
                    line.fail(f"there is no '{source}' above this line. Known: {known}")
            links = {k: v for k, v in options.items() if isinstance(v, str) and not isinstance(v, Ref) and v.split(".")[0] in known}
            items.append({"name": name, "type": kind, "inputs": inputs, "links": links, "line": number_ + first - 1,
                          "parms": {k: str(v) if isinstance(v, Ref) else v for k, v in options.items() if k not in links}})
            known.append(name)
        if not items:
            outer.fail("this block is empty")
        return items

    def do_about(self, line):
        self.spec["description"] = line.take("text")[1:-1]

    def do_control(self, line):
        name, entry = line.take("word"), {}
        line.take("sym", "=")
        if line.peek() == ("word", "color"):
            line.take()
            line.take("sym", "(")
            entry["color"] = True
            entry["default"] = []
            for index in range(3):
                entry["default"].append(float(line.take("num")))
                if index < 2 and line.peek() == ("sym", ","):
                    line.take()
            line.take("sym", ")")
        elif line.peek()[1] in ("on", "off"):
            entry["default"] = line.take() == "on"
        elif line.peek()[0] == "num":
            entry["default"] = number(line.take())
        else:
            entry["default"] = self.value(line)
        if line.peek()[0] == "num":
            entry["min"] = number(line.take())
            line.take("range")
            entry["max"] = number(line.take("num"))
        if line.peek()[0] == "text":
            entry["help"] = line.take()[1:-1]
        self.spec["params"][name] = entry

    def do_path(self, line, body):
        name = line.take("word")
        if body is None:
            line.fail("a path needs { pos = ...; rot = ...; }")
        code = self.vex(line, body)
        self.paths[name] = (f"void path_{name}(float t; export vector pos; export vector rot) {{\n"
                            f"    pos = 0; rot = 0;\n{code}\n}}\n")

    def do_material(self, line):
        name = line.take("word")
        _, self.spec["materials"][name] = self.arguments(line)

    def do_light(self, line):
        name = line.take("word")
        kinds, options = self.arguments(line)
        self.spec["lights"].append({"name": name, "type": kinds[0] if kinds else "grid",
                                    **{k: str(v) if isinstance(v, Ref) else v for k, v in options.items()}})

    def do_camera(self, line):
        view, key = self.spec["camera"], {}
        if line.peek()[0] == "num":
            key["frame"] = number(line.take())
        while line.peek()[0]:
            name = line.take("word")
            line.take("sym", "=")
            value = self.value(line)
            if name in ("eye", "look"):
                key["target" if name == "look" else "eye"] = value
            elif name in ("focal", "fstop"):
                view[name] = float(value)
            else:
                line.fail(f"unknown camera setting '{name}'. Use eye, look, focal or fstop")
        if key:
            key.setdefault("frame", 1)
            if not {"eye", "target"} <= set(key):
                line.fail("a camera position needs eye and look")
            view["keys"].append(key)

    def do_show(self, line):
        self.spec["output"] = line.take("word")

    # Nodes -----------------------------------------------------------------------------------------------------
    def node(self, line, name, body):
        kind = line.take("word")
        if body is not None:
            if kind not in OVER:
                line.fail(f"code runs over {', '.join(OVER)}, not '{kind}'")
            inputs, options = self.arguments(line) if line.peek()[0] else ([], {})
            line.done()
            entry = {"name": name, "over": OVER[kind], "inputs": inputs, "vex": self.vex(line, body).rstrip(),
                     "line": self.body_line}
            entry["before"] = self.paths_used(entry["vex"])
        else:
            inputs, options = self.arguments(line)
            line.done()
            if kind == "emit":
                return self.emit(line, name, inputs, options)
            entry = {"name": name, "type": {"copy": "copytopoints::2.0", "scatter": "scatter::2.0"}.get(kind, kind),
                     "inputs": inputs}
        if "material" in options:
            entry["material"] = options.pop("material")
        entry["parms"] = {key: str(value) if isinstance(value, Ref) else value for key, value in options.items()}
        self.spec["nodes"].append(entry)

    EMIT = {"rate": 10000, "life": 1.0, "speed": 1.0, "spread": 30.0, "axis": [0, 1, 0], "radius": 0.05, "inherit": 1.0,
            "gravity": 9.81, "wind": [0, 0, 0], "drag": 0.5, "ground": -1e6, "bounce": 0.3, "grip": 0.3, "size": 0.01,
            "seed": 1, "start": 0.0, "stop": 1e6, "swirl": 0.0, "swirl_size": 0.5, "local": 0, "birth_steps": 0}

    def emit(self, line, name, inputs, options):
        """Particles born at their own exact moment from a moving, turning emitter."""
        path, target = inputs[0] if len(inputs) == 1 else None, options.pop("object", None)
        if (path is None) == (target is None) or (path and path not in self.paths):
            line.fail(f"emit needs one path defined above ({sorted(self.paths)}) or object=\"/obj/name\"")
        material = options.pop("material", None)
        unknown = set(options) - set(self.EMIT)
        if unknown:
            line.fail(f"emit has no {sorted(unknown)}. It takes {sorted(self.EMIT)}, object and material")

        def code(value):
            if isinstance(value, list):
                return f"set({', '.join(f'float({code(v)})' for v in value)})"
            if isinstance(value, Ref):
                return "(" + re.sub(r"ch\('\.\./\.\./(\w+)'\)", lambda m: self.vex(line, "$" + m[1]), value[1:]) + ")"
            if not isinstance(value, (int, float)):
                line.fail(f"emit cannot use {value!r} as a number")
            return repr(value)
        settings = {key: code(options.get(key, default)) for key, default in self.EMIT.items()}
        rate, life = (options.get(k, self.EMIT[k]) for k in ("rate", "life"))
        plain = lambda v: v[1:] if isinstance(v, Ref) else v
        self.spec["nodes"].append({"name": f"{name}_slots", "type": "pointgenerate", "inputs": [],
                                   "parms": {"npts": f"=ceil(({plain(rate)})*({plain(life)}))+1"}})
        if path:
            place = self.paths[path] + f"""
matrix emitter(float t) {{
    vector pos, rot;
    path_{path}(t, pos, rot);
    matrix m = maketransform(0, 0, pos, rot);
    return m;
}}
"""
        else:
            if not re.fullmatch(r"/obj/[\w/]+", str(target)):
                line.fail("object must be a path such as \"/obj/rocket\"")
            place = f'matrix emitter(float t) {{ return optransform("{target}", t); }}\n'
        template = (ROOT / "vexlib" / "emit.vfl").read_text(encoding="utf-8")
        body = re.sub(r"\bSET_(\w+)\b", lambda m: settings[m[1]], template)
        entry = {"name": name, "over": "points", "inputs": [f"{name}_slots"], "vex": place + body, "parms": {}}
        if material:
            entry["material"] = material
        self.spec["nodes"].append(entry)
        self.spec["velocity_blur"] = True


def compile_shot(source: str) -> dict:
    return Compiler(source).spec


# Library ---------------------------------------------------------------------------------------------------------
_library = None


def library() -> dict[str, str]:
    global _library
    if _library is None:
        text = (ROOT / "vexlib" / "shots.vfl").read_text(encoding="utf-8")
        parts = re.split(r"(?m)^(?=(?:int|float|vector4?|matrix3?|void) hs_)", text)[1:]
        _library = {re.match(r"\w+ (hs_\w+)", part)[1]: part.rstrip() + "\n" for part in parts}
    return _library


def prelude(code: str) -> str:
    """The hs_ functions a snippet uses, ready to go in front of it."""
    needed, stack = set(), re.findall(r"\bhs_\w+(?=\s*\()", code)
    while stack:
        name = stack.pop()
        if name in library() and name not in needed and not re.search(rf"\w+ {name}\([^)]*\)\s*{{", code):
            needed.add(name)
            stack += re.findall(r"\bhs_\w+(?=\s*\()", library()[name])
    return "".join(library()[n] for n in library() if n in needed)
