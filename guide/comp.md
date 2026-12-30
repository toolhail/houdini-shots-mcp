# Comp: finish the picture

A `comp` block runs on every rendered frame, in Houdini's own Copernicus network. It starts from `picture`, and its last
line is the result. The untouched render is kept beside it as `_raw.exr`.

| Goal | Line |
|---|---|
| Halo around bright things | `a = glow(picture, threshold=0.8, bright=1, size=0.05)` |
| Warmer or cooler | `a = colorcorrect(picture, master_mult=[1.08, 1, 0.92])` |
| More contrast | `a = contrast(picture, contrast=1.15, center=0.2)` |
| Colour strength | `a = hsv(picture, satscale=0.85)` |
| Dark corners | `a = vignette(picture, bright=0.4, circle_radius=0.85, blur=0.5)` |
| Lens fringes | `a = chromaticaberration(picture, overallscale=0.02)` |
| Crisper | `a = sharpen(picture, amplitude=0.4)` |
| Join two results | `a = blend(one, two, mode="screen", mask=0.5)` |

Order: glow, lens effects, dark corners, colour. Go for half of what looks right at first.

Any setting can use a control, so `houdini_explore` compares grades. More nodes: `houdini_node_help`, context `cop`.
`houdini_read_shot neon` is a full example.

Only the finished picture is available. Separate passes such as depth are not wired in yet.
