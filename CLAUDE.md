# Instructions for Claude Code

This tool bakes a GLSL shader or a Three.js scene into a sprite sheet for a Roblox `ParticleEmitter`. Read `README.md`
first: it has the install steps, the commands and the Roblox settings. This file covers how to work here.

## Files
- `bake_flipbook.py`: the command. Renders the frames, checks them and writes the sheets. Its docstring is the reference.
- `pixel.py`: the pixel-art steps (snap to palette, outline, glow).
- `three_page.html`: the page that runs Three.js scenes.
- `shaders/`, `scenes/`: the effects. `shaders/common.glsl` is added before every shader in that folder.
- `palettes/*.json`: named colour sets. `bake_all.sh` picks the effect from the start of a set's name.
- `out/`: the results. Not committed.

## Making an effect
1. Ask what it is for, whether it plays once or loops, its colours, and whether it is smooth or pixel art, unless the
   user has said.
2. Start from the closest example. Use a shader for flat shapes and a scene for shapes with depth.
3. Put its colours in a palette set, not in the effect. In a shader, declare each one with `#ifndef NAME`.
4. Bake it, then open `<name>_preview.png` and look at every frame on both backgrounds. `BAKE_OK` only means the
   automatic checks passed, not that it looks good.
5. Give the user the sheet's path and the emitter settings from `README.md`, with `Lifetime` worked out.

## Rules for effects
- Shaders output premultiplied RGBA on transparent black. Layer with `over()` and end with `* cellFade(r)`.
- A one-shot must already show something in frame 1, peaks early and is gone before the last frame.
- A loop must look the same at `iTime = 0` and `iTime = iDuration`. Bake it with `--loop`, which checks this.
- Nothing may touch the edge of the frame.
- `--pixel` needs a palette set of at most 8 colours, `INK` (the outline) included.

## When a bake fails
| Message | Fix |
|---|---|
| `touches its cell border` | make the effect smaller |
| `frame 1 is empty` | start the effect earlier, or give `iTime` a small offset |
| `loop doesn't meet itself` | make every motion repeat a whole number of times in `iDuration` |
| `the glow reaches its padded frame's border` | raise `--glow-pad` |
| `exceed one 1024 px sheet` | lower `--cell`, `--frames` or `--upscale` |

Fix the effect. Don't loosen a check to make a bake pass.

## Changing the tool
- There is no test suite. Run `bash bake_all.sh example` before and after: all five sets must print `BAKE_OK`, and the
  sheets should stay the same unless the change is meant to alter them.
- Keep the licence notice in `THIRD_PARTY_NOTICES.md`.
- Ask before uploading anything to Roblox or publishing anything.
