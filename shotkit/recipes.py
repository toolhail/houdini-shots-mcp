"""Finds the examples and guide pages closest to a plain-language request."""
import math
import re

from . import spec as specs
from .config import GUIDE

SAME = [s.split() for s in (
    "glow bloom neon light lamp emissive shine", "smoke fire pyro explosion fog steam cloud dust trail volume flame",
    "fast speed quick rapid missile rocket car", "spin rotate rotating turn twist tumble", "liquid water splash fluid paint milk ink",
    "break shatter destroy destruction crumble debris shards explode", "particles sparks embers dust flakes swarm snow rain",
    "model modeling modelling build object prop product shape hard-surface mug bottle", "city building street town house architecture skyscraper tower",
    "comp compositing grade grading film grain vignette lens colour color look post", "shader shading material texture surface rust metal glass enamel worn",
    "light lighting studio product photo softbox mood night dark", "text title logo type letters words sign",
    "mountain terrain landscape desert hill ground", "electric lightning arc energy magic plasma",
    "jitter jittering stepping gaps beads substeps flicker popping", "collide collision bounce floor ground hit",
    "simulate simulation solver cloth vellum rigid rbd", "copy instance instancing scatter many orient flip")]
STOP = set("a an the of on in at to and or with for from by is it its that this into over my me i want make create some very no like".split())


def words(text: str) -> list[str]:
    return [w.rstrip("s") if len(w) > 4 else w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP]


def rank(request: str, documents: dict[str, str]) -> list[tuple[float, str]]:
    asked = {w: 1.0 for w in words(request)}
    for group in SAME:
        near = {w.rstrip("s") if len(w) > 4 else w for w in group}
        if near & set(asked):
            for word in near:
                asked.setdefault(word, 0.35)
    bags = {name: set(words(text)) for name, text in documents.items()}
    seen = {w: sum(w in bag for bag in bags.values()) for w in asked}
    score = {name: sum(weight * math.log(1 + len(bags) / seen[w]) for w, weight in asked.items() if w in bag)
             for name, bag in bags.items()}
    return sorted(((round(s, 2), n) for n, s in score.items()), reverse=True)


def start(request: str, examples: int = 2) -> dict:
    shots, sources = {}, {}
    for path in specs.files():
        try:
            shots[path.stem], sources[path.stem] = specs.load(path.stem)
        except specs.ShotError:
            continue
    ranked = rank(request, {n: f"{n} {s['title']} {s['prompt']} {s['description']}" for n, s in shots.items()})
    best = [n for score, n in ranked if score > 0 and sources[n].lstrip().startswith(("shot", "#"))][:examples]
    pages = {p.stem: p.read_text(encoding="utf-8") for p in GUIDE.glob("*.md") if p.stem not in ("language", "sources")}
    ranked_pages = rank(request, {n: n.replace("_", " ") + " " + t[:600] for n, t in pages.items()})
    guide = [n for score, n in ranked_pages if score > 1.2][:1]
    return {"language": (GUIDE / "language.md").read_text(encoding="utf-8"),
            "examples": {n: sources[n] for n in best}, "guide": {n: pages[n] for n in guide},
            "other_examples": {n: shots[n]["prompt"] or shots[n]["title"] for _, n in ranked if n not in best},
            "other_guides": [n for n in pages if n not in guide]}
