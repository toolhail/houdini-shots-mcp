# The shot format: what a prompt is turned into

The person writes a plain prompt. The agent writes this, one statement per line, and sends it to `houdini_make_shot`.
`#` starts a comment. Lines may continue inside brackets. Define things before using them.

```shot
shot "Hello" frames 48 fps 24
prompt "A field of blue boxes moving like water."
about "Boxes ripple on a grid."
control height = 0.6 0.0..5.0 "Wave height"
control tint = color(0.2, 0.5, 1)

base = grid(size=[6, 6], rows=20, cols=20)
wave = points(base) {
    v@P.y = (sin(v@P.x * 2 + @Time * 5) * 0.5 + 0.5) * $height;
    f@pscale = 0.22;
    v@Cd = $tint * fit(v@P.y, 0, $height, 0.3, 1.2);
}
cube = box()
boxes = copy(cube, wave, material=paint)

material paint(color=[1, 1, 1], basecolor_usePointColor=1, rough=0.3)
light key(grid, pos=[4, 6, 4], size=[3, 3], exposure=7)
light sky(env, color=[0.4, 0.5, 0.7], exposure=-1.5)
camera focal=40
camera 1 eye=[5, 4, 7] look=[0, 0.3, 0]
camera 48 eye=[3, 3, 7] look=[0, 0.3, 0]
```

## Statements

| Statement | Meaning |
|---|---|
| `shot "Title" frames 96 fps 24 blur off` | First line. fps defaults to 24. `blur off` for shapes that change completely each frame |
| `prompt "..."` | The request in the person's own words. It helps find this shot again later |
| `control name = 2.0 0..10 "Help"` | A slider. `3` is whole, `3.0` is decimal, `on`/`off`, `"text"`, `[x, y, z]`, `color(r, g, b)` |
| `name = nodetype(input, input, setting=value)` | Any Houdini geometry node. Settings use Houdini's own names: ask `houdini_node_help` |
| `name = points(input) { VEX }` | VEX over `points`, `prims`, `vertices` or `detail` (once). Inputs optional |
| `path name { pos = ...; rot = ...; }` | Motion as VEX from `t` in seconds. `rot` in degrees |
| `name = emit(path, rate=..., ...)` | Particles from a moving, turning emitter. See `houdini_guide fast_emitters` |
| `material name(color=[..], rough=.3, metallic=0, emission=[..], emitint=5)` | Principled Shader settings also work |
| `shader name { ... }` | A material from MaterialX nodes, one per line. See `houdini_guide shading` |
| `light name(grid, pos=[..], size=[..], color=[..], exposure=6)` | `grid`, `sphere`, `disk`, `point`, `distant` or `env`. Also `kelvin=3200`, `aim=[..]`, `map="file.hdr"`. Aims at the first look point. None given: a default rig |
| `camera 1 eye=[..] look=[..]`, `camera focal=50 fstop=2.8` | Positions by frame, eased between |
| `comp { name = glow(picture, ..) }` | Finishing on the rendered `picture`, one node per line. See `houdini_guide comp` |
| `show name` | Output node. Defaults to the last one |

- `$name` reads a control, in VEX and in settings. Settings allow sums: `rows=$n * 2 + 1`.
- `material=name` works on any node. `copy` is Copy to Points, `scatter` is the current Scatter.
- A path can be called from VEX: `vector pos, rot; path_name(@Time, pos, rot);`
- Text in settings goes in quotes. A bare word, `on` or `off` also works.
- In `shader` and `comp`, name another line to connect it: `mix(fg=rust, bg=paint, mix=noise)`. Pick an output with a dot:
  `axis.outy`.
- Set a repeating row's count before its rows: `numsources=1, source_volume1="density"`.

## Ready-made VEX

Call these anywhere. Only the ones used are copied into the scene, so it opens without this tool.

| Function | Use |
|---|---|
| `hs_rand(id, seed, slot)` | Repeatable random, 0 to 1. A new slot gives an unrelated number |
| `hs_dir(id, seed, slot)`, `hs_cone(axis, degrees, id, seed)` | Even random directions |
| `hs_air_pos(p, v, pull, wind, drag, t)`, `hs_air_vel(v, pull, wind, drag, t)` | Exact flight with drag |
| `hs_fly(p, v, pull, wind, drag, t, ground, bounce, grip)` | Flight with exact bounces. Changes p and v, returns hits |
| `hs_ease(u)`, `hs_spring(t, speed, damping)` | 0 to 1 timing |
| `hs_ridge(at, layers)`, `hs_swirl(at, size, t, seed)` | Mountain noise, swirling offset |
| `hs_face(direction)` | Orientation pointing +Z along a direction |

## Habits that make shots quick

1. Work out motion from `@Time` in VEX. Any frame then renders alone and nothing needs caching.
2. Make what you may want to change a control, then use `houdini_explore` to compare several settings in one call.
3. Keep test pictures small: width 480, 12 samples, one or two frames.
4. Read the errors. They name the line, and suggest close matches for wrong names.
