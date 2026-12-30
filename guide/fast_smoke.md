# Fast smoke and fire: puffs with holes, hidden stepping, which space to use

**Rule 1: sweep the source.** Give the solver every particle born since the last solver step, spread along the whole
path. That is `emit` with `life` of one step: `1/24` at 24 fps with one step, `1/24/$steps` otherwise.

**Rule 2: exact births, then 2 to 4 solver steps.** Exact births close the holes, but one step still leaves faint lumps:
the solver slows the exhaust as it pushes air, so a new batch does not quite meet the last one. A few steps fix that.
Faster exhaust needs more. The emitter's own speed no longer matters much.

Measured on a 45 m/s rocket with turbulence off (`tests/check_smoke.py`). Ripple is the density wave at frame spacing,
0 is smooth. Thinnest is the weakest slice of the trail, average is 1:

| Setup | Ripple | Thinnest |
|---|---|---|
| Usual, born on frames, 1 step | 1.15 | 0, real holes |
| Usual, born on steps, 4 steps | 0.031 | 0.25 |
| Usual, born on steps, 10 steps | 0.003 | 0.69 |
| Exact, 1 step | 0.239 | 0.17 |
| Exact, 2 steps | 0.013 | 0.26 |
| Exact, 4 steps | 0.001 | 0.40 |
| Exact, 4 steps, exhaust 14 m/s instead of 5 | 0.005 | 0.37 |

Turbulence can hide stepping in a still. Turn it off when checking.

**Rule 3: choose the space by where the smoke lives.**

| Case | Space | Why |
|---|---|---|
| Long trail behind a rocket, car or missile | World | Old smoke hardly moves. The sparse solver only pays for smoke. The ground is simply there |
| Flame or steam that stays near the emitter | Follow its position (`local=1`), wind = minus its velocity | Small box, low speeds |
| Either, with a turning emitter | Never follow rotation | Gravity, ground and wind would swing. Turn the source instead |

The second and third rows are reasoning, not measured here. When following position with a ground, move the ground opposite to the emitter. Speeding up also pushes on the air: the
changing wind has to reach all of the box, not only new air.

**Quick look first:** double the voxel size for about 8 times fewer voxels, judge motion, then refine. Detail changes
how smoke moves, so check once at final size.

`houdini_read_shot rocket` is a full example: source, solver, ground, look, camera.

Smoke depends on earlier frames, so the first render of a late frame simulates everything before it.
