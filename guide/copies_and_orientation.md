# Copies that flip, pop, jitter or lose their colour

**Flipping.** With only `N` or `v`, Houdini has to guess the twist, and the guess jumps when the direction nears the up
vector. Set `p@orient` yourself: it overrides `N`, `v` and `up`.

- Point along motion: `p@orient = hs_face(v@v);`
- Tumble: turn around a fixed random axis by an angle worked out from age, so it is the same on every visit:
  `p@orient = quaternion(f@age * 6, hs_dir(i@id, 1, 5));`
- Along a curve: carry the orientation from point to point, turning each by the smallest rotation between neighbouring
  tangents (parallel transport). On closed curves, spread the leftover twist over the length. Houdini's Orientation
  Along Curve node does this too.

**Random values that change every frame.** Seeds based on `@ptnum` shuffle when points are born or die. Use `i@id`.

**Popping in and out.** Scale by age: `f@pscale *= smooth(0, 0.1, f@u) * (1 - smooth(0.8, 1, f@u));`

**Shaky motion blur.** Copies need `v`, and a point count that does not change inside the shutter. `emit` keeps its
count fixed for this reason.

**Colour missing on copies.** A Copy to Points node made by script has an empty "attributes from target" list. This tool
fills it in.

**Slow with many copies.** Turn on `pack=on` so copies share one shape. For dust and sparks skip copies: points with
`pscale` render as spheres.

```shot
shot "Tumbling chips" frames 48
path still { pos = set(0, 1, 0); }
drops = emit(still, rate=900, life=1.6, speed=5, spread=35, ground=0, bounce=0.35, size=0.12)
turned = points(drops) {
    p@orient = quaternion(max(f@age, 0) * (4 + 8 * hs_rand(i@id, 1, 3)), hs_dir(i@id, 1, 5));
    if (f@pscale > 0) f@pscale *= smooth(0, 0.1, f@u) * (1 - smooth(0.85, 1, f@u));
    v@Cd = set(hs_rand(i@id, 1, 6), 0.4, 0.9);
}
chip = box(size=[1, 0.3, 0.7])
chips = copy(chip, turned, pack=on)
camera 1 eye=[0, 2, 8] look=[0, 1, 0]
```
