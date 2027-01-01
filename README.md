# Roblox flipbook baker

Roblox can't run custom shaders. This tool bakes an animated effect into a sprite sheet that a `ParticleEmitter` can
play, from either a **GLSL shader** or a **Three.js scene**.

![Five example effects: a pop, a coin glint, a looping sparkle, a hit star and a pixel-art gem](media/effects.gif)

- **Recolour without editing the effect.** Colours come from a palette file, so one effect can serve many games.
- **Pixel-art mode.** Snaps every pixel to your palette, adds a 1 px outline and makes a separate soft glow sheet.
- **Catches common mistakes.** The bake fails if a frame would bleed into its neighbour, a loop doesn't join up, the
  sheet is over 1024 px, or a one-shot's first frame is empty.

## Install

You need Python 3.10 or newer. Node.js is only for Three.js scenes.

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium
npm ci
```

`npm ci` downloads Three.js; skip it if you only bake shaders. Developed and tested on Windows with Python 3.12. Other
systems are untested.

## Bake

All the examples (on Windows, run this in Git Bash):

```bash
bash bake_all.sh example
```

One shader:

```bash
python bake_flipbook.py shaders/pop.glsl out --palette palettes/example.json --set pop_lime
```

One pixel-art scene:

```bash
python bake_flipbook.py scenes/gem_burst.js out --palette palettes/example.json --set gem_violet --pixel 64 --upscale 4
```

Each bake prints `BAKE_OK` with the details, or `BAKE_FAIL` with the reason. It also saves a `_preview.png` showing every
frame on a bright and a dark background. `python bake_flipbook.py --help` lists every option.

## Examples

| Effect | For | Plays |
|---|---|---|
| `shaders/pop.glsl` | something appearing or bursting open | once |
| `shaders/coin_shine.glsl` | the glint when money lands | once |
| `shaders/sparkle_loop.glsl` | a reward that is ready to collect | loop (bake with `--loop`) |
| `shaders/hit_star.glsl` | a comic hit | once |
| `scenes/gem_burst.js` | a pixel-art gem reveal, in 3D | once |

Shaders are soft by default. Add `--define INK_W=0.014` for an ink outline.

## Use it in Roblox

Upload the sheet as an image, set it as the emitter's `Texture`, then:

| Property | Value |
|---|---|
| `FlipbookLayout` | `Grid4x4` for 16 frames, `Grid8x8` for 64 |
| `FlipbookMode` | `OneShot` for bursts, `Loop` for loops |
| `Lifetime` | frames / fps (16 / 30 = 0.533) |
| `Rate`, `Speed` | 0 and 0, then call `:Emit(1)`. For a loop, `Rate` = 1 / `Lifetime` |
| `LightInfluence` | 0 |
| `LightEmission` | 0.5 is a good start |

Pixel-art mode writes two sheets, `.core.png` and `.glow.png`, plus a `.json` with the frame sizes. Draw the glow behind
the core. Roblox smooths particle textures, so use `--upscale` to keep the pixels crisp in an emitter.

## Make your own

**Shader:** write a Shadertoy-style `mainImage` that outputs premultiplied RGBA on transparent black. You get `iTime`,
`iResolution` and `iDuration` (the sheet's length in seconds). Wrap each colour in `#ifndef` so a palette can replace it.
`shaders/common.glsl` is included automatically and has helpers for shapes, outlines and fades. Start from `pop.glsl`.

**Scene:** export a function that returns `{scene, camera, update(t)}`. You get `THREE`, `colors`, `defines`, `duration`
and `aspect`. Use `MeshBasicMaterial`. In pixel-art mode, put sparks and flashes on layer 1 (`mesh.layers.set(1)`) so they
are drawn without an outline. Start from `gem_burst.js`.

**With Claude Code:** open this folder in it and describe the effect you want. [CLAUDE.md](CLAUDE.md) tells it how the
tool works.

**Palette:** a JSON file of named sets, each mapping the effect's colour names to `#RRGGBB`.

## Limits

- Sheets go up to 1024 x 1024 px.
- Scenes run in your own browser engine with other websites blocked, but they are still code. Only bake scenes you trust.
- Only the pop and the hit star have been played in Roblox Studio so far. The other examples have not been checked in
  an emitter yet.

## Credits

- The WebGL setup is adapted from [anyvfx](https://github.com/gokayfem/anyvfx) by gokayfem (MIT). Its licence is in
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- The shaders were written with help from gokayfem's [shader-skills](https://github.com/gokayfem/shader-skills).
- The separate core and glow layers follow the approach in Roblox's 2.5D demo.
- Scenes are rendered with [Three.js](https://threejs.org).
- Built with AI help (Claude).

MIT licence: see [LICENSE](LICENSE).
