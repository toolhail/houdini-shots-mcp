# Choosing a method: direct VEX, a solver, or both

Geometry nodes work out each frame alone. Solvers need every earlier frame, so they cost more to change and to seek.
Start at the top of this list and stop at the first that fits.

1. **Direct from time.** Paths, springs, waves, sparks, debris on a flat floor, growth, assembly. Pictures in seconds.
2. **Direct motion, solver finish.** Animate the big move directly, and let a solver add contact or jiggle.
   Rigid bodies: soft pin constraints pull pieces towards the animation. Cloth and soft bodies: Vellum pins with target
   motion. Hair and leaves: move the guides with the surface first, then simulate only the lag.
3. **Full solver.** Stacking, crowds of touching objects, liquid that splashes on itself, cloth against itself, smoke.

**Animated value ignored inside a solver?** Most solver inputs are read once, at the start. Look for a setting that
re-reads it, or bring it in each step with a wrangle or a SOP solver.

**Jitter in a solver, in order of what to try**

1. Scale. Work in metres. Tiny or huge objects upset the default tolerances.
2. Overlap at the start. Look at the first frame: touching pieces push apart hard.
3. Collision shapes. Use convex pieces for rigid bodies. Concave ones shake.
4. Substeps before iterations. For Vellum, a few substeps with fewer iterations usually beats one with many.
5. Speed. Nothing should move more than its own thickness in a substep. If only the *source* is fast, see `fast_emitters`.
6. Sleep settings, last. They hide jitter in piles, and also stop slow real motion.

These come from general practice and the sources in `houdini_guide sources`, not from measurements here.
