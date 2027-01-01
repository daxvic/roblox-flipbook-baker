"""Pixel-art steps for baked frames: shrink a supersampled render onto the sprite's pixel grid, snap every pixel to a
fixed palette, draw a one-pixel outline, and make the soft glow copy the engine adds on top.

The palette is a set from a palettes/*.json file (NAME -> "#RRGGBB"). The colour named INK is kept for the outline;
every other colour can fill a pixel. Snapping to fixed colours (never a per-frame pick) keeps an effect from
flickering and keeps it on the game's ramps.
"""
import re

import numpy as np
from PIL import Image, ImageFilter

INK = "INK"
COVERAGE = 0.5  # share of a pixel's block the render must cover for the pixel to be drawn
HEX = re.compile(r"^#([0-9a-fA-F]{6})$")


def rgb(value: str) -> tuple[int, int, int]:
    m = HEX.match(value)
    if not m:
        raise ValueError(f"need #RRGGBB, got {value!r}")
    return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))


def nearest(colors: np.ndarray, palette: np.ndarray) -> np.ndarray:
    """Index of the nearest palette colour for each colour (redmean distance: close to how the eye ranks them)."""
    c = colors[:, None, :]
    p = palette[None, :, :]
    mean_r = (c[..., 0] + p[..., 0]) / 2
    d = c - p
    dist = (2 + mean_r / 256) * d[..., 0] ** 2 + 4 * d[..., 1] ** 2 + (2 + (255 - mean_r) / 256) * d[..., 2] ** 2
    return dist.argmin(axis=1)


def snap(frame: Image.Image, size: tuple[int, int], palette: dict[str, str]) -> np.ndarray:
    """The frame (a whole multiple of `size`) as width x height hard pixels (RGBA uint8) in the palette's fill
    colours: a pixel is drawn when the render covers at least COVERAGE of its block."""
    w, h = size
    a = np.asarray(frame.convert("RGBA"), dtype=np.float32) / 255
    ss = a.shape[1] // w
    if ss * w != a.shape[1] or ss * h != a.shape[0]:
        raise ValueError(f"render {a.shape[1]}x{a.shape[0]} is not a whole multiple of the {w}x{h} grid")
    blocks = a.reshape(h, ss, w, ss, 4)
    alpha = blocks[..., 3].mean(axis=(1, 3))
    premultiplied = (blocks[..., :3] * blocks[..., 3:]).mean(axis=(1, 3))
    drawn = alpha >= COVERAGE
    fill_rgb = np.array([rgb(v) for k, v in palette.items() if k != INK], dtype=np.float32)
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[drawn, :3] = fill_rgb[nearest(premultiplied[drawn] / alpha[drawn][:, None] * 255, fill_rgb)].astype(np.uint8)
    out[drawn, 3] = 255
    return out


def pixelate(inked: Image.Image, bare: Image.Image | None, size: tuple[int, int],
             palette: dict[str, str]) -> tuple[Image.Image, Image.Image]:
    """Two render passes as (fill, core) pixel frames. `inked` (the scene's outlined pieces, such as a blade) gets
    the 1 px INK outline when the palette has INK; `bare` (light: sparks, flashes) draws over it with none, since an
    outline makes a spark read as a solid pebble. `fill` is both without the outline (the glow is made from it)."""
    fill = snap(inked, size, palette)
    core = fill.copy()
    if INK in palette:
        drawn = fill[..., 3] > 0
        grown = drawn.copy()
        grown[1:] |= drawn[:-1]
        grown[:-1] |= drawn[1:]
        grown[:, 1:] |= drawn[:, :-1]
        grown[:, :-1] |= drawn[:, 1:]
        ring = grown & ~drawn
        core[ring, :3] = rgb(palette[INK])
        core[ring, 3] = 255
    if bare is not None:
        light = snap(bare, size, palette)
        lit = light[..., 3] > 0
        fill[lit] = light[lit]
        core[lit] = light[lit]
    return Image.fromarray(fill), Image.fromarray(core)


def glow(fill: Image.Image, blur_px: float, gain: float, pad: int, scale: float) -> Image.Image:
    """The soft layer drawn behind the core (as Roblox's 2.5D demo does): the fill with `pad` clear art pixels on
    every side so the glow can spread past the core's edge, blurred without dark edges (colours blurred with their
    alpha), alpha raised by `gain`, then shrunk to `scale` sheet pixels per art pixel (the engine draws it smooth,
    so half size loses nothing). Made from the fill, not the outlined core, so the outline adds no dark haze."""
    padded = Image.new("RGBA", (fill.width + 2 * pad, fill.height + 2 * pad), (0, 0, 0, 0))
    padded.paste(fill, (pad, pad))
    a = np.asarray(padded, dtype=np.float32) / 255
    alpha = a[..., 3:]
    blur = ImageFilter.GaussianBlur(blur_px)

    def blurred(channel: np.ndarray) -> np.ndarray:
        return np.asarray(Image.fromarray((channel * 255).round().astype(np.uint8)).filter(blur), dtype=np.float32) / 255

    color = np.stack([blurred(c) for c in (a[..., :3] * alpha).transpose(2, 0, 1)], axis=2)
    soft = blurred(alpha[..., 0])[..., None]
    out = np.concatenate([np.where(soft > 0, color / np.maximum(soft, 1e-6), 0), soft * gain], axis=2)
    full = Image.fromarray((np.clip(out, 0, 1) * 255).round().astype(np.uint8))
    size = (max(1, round(full.width * scale)), max(1, round(full.height * scale)))
    return full if scale == 1 else full.resize(size, Image.BOX)


def upscale(image: Image.Image, factor: int) -> Image.Image:
    """Each pixel as a factor x factor block, for engines that smooth textures (ParticleEmitter)."""
    return image if factor == 1 else image.resize((image.width * factor, image.height * factor), Image.NEAREST)
