# Shaders: build a material from a description

`material` is enough for one even surface. Use `shader` when the surface varies: rust, wood, worn paint, wet ground.
Any MaterialX node works, without its `mtlx` prefix. The block needs a `standard_surface`. Works in both Karma engines.

Build in this order: **pattern** (noise), **mask** (sharpen it), **colours** (mix by the mask), **roughness** (mix by the
same mask, this is what sells it), then surface, then displacement if the outline must change.

```shot
shot "Worn copper" frames 24
prompt "Old copper with green patina in the hollows."
control age = 0.5 0.2..0.8 "Lower means more patina"

ball = sphere(type="poly", rad=[1, 1, 1], freq=60, t=[0, 1, 0])
floor = grid(size=[20, 20], material=plain)
thing = null(ball, material=copper)
all = merge(thing, floor)

shader copper {
    large = unifiednoise3d(freq=[2, 2, 2], octaves=5)
    fine = unifiednoise3d(freq=[14, 14, 14], octaves=3)
    broken = mix(fg=fine, bg=large, mix=0.2)
    mask = smoothstep(in=broken, low=$age - 0.06, high=$age + 0.06)
    colour = mix(fg=[0.8, 0.32, 0.16], bg=[0.12, 0.38, 0.3], mix=mask)
    metal = mix(fg=1.0, bg=0.0, mix=mask)
    rough = mix(fg=0.22, bg=0.8, mix=mask)
    look = standard_surface(base=1, base_color=colour, metalness=metal, specular_roughness=rough)
    bumps = displacement(displacement=broken, scale=0.04)
}
material plain(color=[0.4, 0.4, 0.42], rough=0.5)
camera 1 eye=[0, 1.6, 5] look=[0, 1, 0]
```

- **Point colour or any attribute:** `tint = geompropvalue(geomprop="Cd", signature="color3")`. For numbers leave
  `signature` out; for vectors use `"vector3"`.
- **Colour or number version:** picked for you when a colour goes in. Otherwise set `signature` yourself.
- **Swimming texture on moving things:** noise sticks to the object's space. If points deform, store the rest position in
  an attribute and use it: `noise(position=rest)`.
- **Glass:** `standard_surface(transmission=1, specular_IOR=1.5, specular_roughness=0)`. Give it thickness.
- **Glow:** `emission=5, emission_color=[..]`. Add a `comp` glow for the halo.
- **Picture on a surface:** `tiledimage(file="C:/path/wood.jpg", signature="color3")`. Needs UVs, from `uvunwrap` or `texture`.
- Principled Shader settings belong to `material`, not here. Look names up with `houdini_node_help`, context `vop`.
