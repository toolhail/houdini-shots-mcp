# Modeling: objects, props and buildings from a description

Pick the method by the shape:

| Shape | Method |
|---|---|
| Round: mug, bottle, wheel, lamp | Draw half the outline, `revolve` it around Y |
| Pipe, cable, handle, rail | Draw a line, `sweep` a tube along it |
| Hard-edged: device, crate, robot part | `box` pieces, `boolean` cuts, `polybevel` edges |
| Repeated: bricks, windows, bolts, towers | One piece, `copy` onto points |
| Letters and logos | `font`, then `polyextrude` |
| Soft: stone, cushion, blob | Overlapping shapes, `vdbfrompolygons`, smooth, `convertvdb` |

What makes a model look real:

- **Size.** Work in metres and state the real size in a control. Light and depth of field depend on it.
- **Edges.** Nothing real is perfectly sharp. A small bevel catches light.
- **Thickness.** Give walls an inside. A mug is an outline that comes back down.
- **Normals.** Finish with `normal(x, type="typevertex", cuspangle=40)` for smooth curves and crisp corners.
- **Check it** from two angles, with a light from the side.

```shot
shot "Speaker" frames 48
prompt "Model a small wooden speaker with two round drivers."
control width = 0.6 0.2..2.0

body = box(size=[$width, 1, 0.5], t=[0, 0.5, 0])
points_ = detail() {
    addpoint(0, set(0, 0.32, 0.25));
    addpoint(0, set(0, 0.74, 0.25));
    setpointattrib(0, "pscale", 0, 0.2);
    setpointattrib(0, "pscale", 1, 0.11);
    for (int i = 0; i < 2; i++) setpointattrib(0, "orient", i, quaternion(radians(90), {1, 0, 0}));
}
plug = tube(type="poly", rad=[1, 1], height=0.8, rows=2, cols=64, cap=on)
plugs = copy(plug, points_)
cut = boolean::2.0(body, plugs, booleanop="subtract")
soft = polybevel::3.0(cut, offset=0.008, divisions=3, ignoreflatedges=on)
cabinet = normal(soft, type="typevertex", cuspangle=40, material=wood)
cone_line = detail() {
    vector p[] = array({0, -.25, 0}, {.25, -.28, 0}, {.8, -.02, 0}, {.88, .06, 0}, {.97, 0, 0});
    int line = addprim(0, "polyline");
    foreach (vector at; p) addvertex(0, line, addpoint(0, at));
}
cone = revolve(cone_line, divs=64)
cones = copy(cone, points_)
drivers = normal(cones, type="typevertex", cuspangle=40, material=rubber)
floor = grid(size=[12, 12], material=grey)
all = merge(cabinet, drivers, floor)

shader wood {
    grain = unifiednoise3d(freq=[14, 0.9, 14], octaves=5)
    colour = mix(fg=[0.36, 0.17, 0.07], bg=[0.16, 0.065, 0.025], mix=grain)
    look = standard_surface(base=1, base_color=colour, specular_roughness=0.35)
}
material rubber(color=[0.02, 0.02, 0.022], rough=0.45)
material grey(color=[0.5, 0.5, 0.5], rough=0.7)
camera focal=60
camera 1 eye=[1.5, 1.2, 3.4] look=[0, 0.5, 0]
```
