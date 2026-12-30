# Lighting: mood words turned into lights

Start with one light. Add another only to fix something you can name.

1. **Key** shapes the subject. Put it to the side and above, not beside the camera.
2. **Edge** from behind separates the subject from a dark background.
3. **Fill** is weak and large, usually `env`. It decides how dark the shadows are.

Each +1 of `exposure` doubles the light. Lights weaken with distance, except `distant` and `env`.

| Word in the prompt | Setup |
|---|---|
| Product, clean | Large key, large weak fill, bright edge, `kelvin` 5000 to 6000 |
| Dramatic, noir | One small hard key from the side, almost no fill |
| Sunset, warm | `distant` low sun at 2500 to 3500, bluish `env` |
| Night | Very weak blue `env`, small warm lights inside the scene |
| Overcast, soft | `env` only, neutral |
| Sci-fi, neon | Two opposite coloured edges, weak key |

Size makes softness: a bigger or closer light gives softer shadows. Kelvin below 5000 looks warm, above 7000 cool.

```shot
shot "Dramatic bust" frames 24
prompt "A marble pig head on display with dramatic side light."
control key_power = 3.2 0.0..12.0
control fill_power = -6.0 -8.0..2.0

head = testgeometry_pighead(t=[0, 0.9, 0], uniformscale=0.9)
stone = null(head, material=marble)
floor = grid(size=[20, 20], material=dark)
all = merge(stone, floor)
material marble(color=[0.75, 0.73, 0.7], rough=0.35)
material dark(color=[0.08, 0.08, 0.09], rough=0.3)

light key(grid, pos=[-3, 2.6, 1], size=[0.6, 0.6], kelvin=4300, exposure=$key_power, aim=[0, 0.9, 0])
light edge(grid, pos=[2.4, 2.4, -2.4], size=[0.4, 1.6], kelvin=8000, exposure=3, aim=[0, 0.9, 0])
light fill(env, color=[0.6, 0.7, 1], exposure=$fill_power)
camera focal=70
camera 1 eye=[0.8, 1.2, 5] look=[0, 0.9, 0]
```

Because exposure can be a control, one `houdini_explore` call shows several moods side by side.
A photo environment: `light sky(env, map="C:/path/studio.hdr")`.
