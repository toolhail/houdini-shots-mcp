# Fast emitters: gaps, beads and jitter, even with many substeps

**Looks like:** beads or stripes along the trail, spokes from a spinning emitter, particles shifting between frames.

**Cause:** particles are born on frames or substeps, so they start from a few emitter positions. Substeps only move the
beads closer together, at full cost. Random "jitter birth time" helps only if position, rotation *and* velocity are all
read at the jittered moment; otherwise particles get the right age in the wrong place.

**Answer:** give each particle its own exact birth moment and read the emitter at that moment. `emit` does this:

1. Particle `n` is born at `(n + random) / rate` seconds. Frames play no part.
2. Position comes from the emitter's transform at that moment.
3. Velocity comes from the motion of that very point, so it includes the emitter's travel *and* its spin.
4. Flight, drag and bounces are solved exactly from birth to now, in the world.

```shot
shot "Spinner" frames 72
path fly { pos = set(sin(t * 6) * 4, 2, cos(t * 5) * 3); rot = set(0, t * 2000, t * 500); }
sparks = emit(fly, rate=80000, life=0.8, speed=5, spread=12, axis=[1, 0, 0], inherit=0.3, drag=1, ground=0, bounce=0.4)
material hot(color=[0, 0, 0], emission=[1, 0.4, 0.1], emitint=5)
lit = null(sparks, material=hot)
camera 1 eye=[0, 3, 12] look=[0, 1.2, 0]
```

Measured with a spinning emitter covering 5 m in both directions, 24,000 births per second (`tests/check_emit.py`):

| Birth | Largest gap along the path |
|---|---|
| On frames | 2.27 m |
| 10 substeps | 0.23 m |
| 100 substeps | 0.023 m |
| Exact, no substeps | 0.004 m |

## The ground, when the emitter turns

Simulating "at the centre of the world" by undoing the emitter's motion breaks here: if you also undo rotation, the
ground tilts and gravity swings. Undo at most the *position*. `emit` avoids the question, since births use the
emitter's space and flight uses the world's.

## Settings

`rate`, `life`, `speed`, `spread` (degrees), `axis` (in the emitter's space), `radius`, `inherit` (0 to 1), `gravity`,
`wind`, `drag`, `ground` (height), `bounce`, `grip`, `size`, `seed`, `start`, `stop` (seconds), `swirl`, `swirl_size`,
`local` (1 follows the emitter's position), `birth_steps` (0 is exact; 1 is birth on frames, 10 on ten substeps, to compare).
For an animated object: `emit(object="/obj/rocket", rate=...)`.

Gives `v`, `id`, `age`, `life`, `u` (0 at birth, 1 at death) and `hits`. Unused points have `age` below 0 and no size.

## Limits

- The ground is flat. For other colliders use a POP network: feed it `emit` with a life of one frame as its source, so
  births stay exact, then let POPs handle collisions.
- Particles do not affect each other.
- `rate` and `life` should not be animated: they number the particles. Use `start`, `stop`, or hide some by `id`.

## If you must use POPs

Source from points already spread over the last frame of motion, each carrying its own `v`. Emit "All Points" with
jitter off, so they are not jittered twice.
