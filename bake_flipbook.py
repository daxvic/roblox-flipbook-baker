"""Bake an effect into Roblox flipbook sheets, from a GLSL shader or a Three.js scene.

  python bake_flipbook.py <source.glsl|source.js> <out_dir> [--palette FILE.json --set NAME] [--grid 4]
                          [--frames N --columns N] [--cell 256] [--fps 30] [--loop] [--name sheet]
                          [--define NAME=number] [--suffix _x] [--pixel PX [--upscale K] [--glow-blur PX]]

Sources:
  .glsl  Shadertoy-style mainImage writing premultiplied RGBA on transparent black. Uniforms: iResolution, iTime
         (frame i at i / fps) and iDuration (frames / fps; a loop's period). Palette colours and --define values
         arrive as #defines before the shader (which declares defaults with #ifndef); a `common.glsl` next to it
         is included first.
  .js    An ES module whose default export is ({THREE, colors, defines, duration}) => {scene, camera, update(t)}.
         `colors` maps each palette name to a THREE.Color, `defines` each --define to its number. It may import
         "three" and files next to it. Rendered on transparent black.

Modes:
  default   One sheet, <name>.png, at --cell px a frame (soft alpha; what ParticleEmitter flipbooks take).
  --pixel   Pixel art: rendered at 4x, shrunk to PX x PX, every pixel snapped to the palette set's fill colours, an
            outline in its INK colour (pixel.py). Writes <name>.core.png (hard pixels), <name>.glow.png (a soft copy
            the engine adds on top) and <name>.json (cell size, columns, rows, frames, frameMs). --upscale K draws
            each pixel as a K x K block, for engines that smooth textures (ParticleEmitter).

Frames run left to right, top to bottom (Roblox Grid order). Also writes <name>_preview.png over a bright and a
dark background. Prints BAKE_OK <json> or BAKE_FAIL <reason>. Fails when a frame touches its cell border (it would
bleed into the next frame), every frame is empty, frame 1 is empty for a one-shot (low-memory phones freeze
flipbooks on frame 1), a --loop doesn't meet itself, or a pixel sheet uses a colour outside its palette.
"""
# The GLSL page's WebGL setup is adapted from gokayfem/anyvfx (MIT); see THIRD_PARTY_NOTICES.md.
import argparse
import base64
import io
import json
import mimetypes
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

import pixel

HERE = Path(__file__).resolve().parent
ORIGIN = "http://flipbook.local"
SUPERSAMPLE = 4  # --pixel renders at this many times the pixel grid, so each pixel averages a block
MAX_SHEET_PX = 1024
PREVIEW_BACKGROUNDS = [(132, 200, 92, 255), (34, 38, 58, 255)]  # a bright and a dark game
NAME = re.compile(r"[A-Z][A-Z0-9_]*")

GLSL_PAGE = """<!doctype html><canvas id=c></canvas><script>
window.runGlsl = (src, w, h, times, dur) => {
  const c = document.getElementById('c'); c.width = w; c.height = h;
  const gl = c.getContext('webgl2', {preserveDrawingBuffer: true, antialias: false, alpha: true,
                                     premultipliedAlpha: true});
  if (!gl) return {error: 'WebGL2 not available'};
  const sh = (type, s) => { const o = gl.createShader(type); gl.shaderSource(o, s); gl.compileShader(o);
    if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o; };
  let pr;
  try {
    pr = gl.createProgram();
    gl.attachShader(pr, sh(gl.VERTEX_SHADER, '#version 300 es\\nin vec2 p;void main(){gl_Position=vec4(p,0,1);}'));
    gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, '#version 300 es\\nprecision highp float;uniform vec3 iResolution;' +
      'uniform float iTime;uniform float iDuration;out vec4 _o;\\n' + src +
      '\\nvoid main(){vec4 c=vec4(0);mainImage(c,gl_FragCoord.xy);_o=c;}'));
    gl.linkProgram(pr);
    if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) return {error: gl.getProgramInfoLog(pr)};
  } catch (e) { return {error: String(e)}; }
  gl.useProgram(pr);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1,3,-1,-1,3]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(pr, 'p'); gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  gl.uniform3f(gl.getUniformLocation(pr, 'iResolution'), w, h, 1);
  gl.uniform1f(gl.getUniformLocation(pr, 'iDuration'), dur);
  const out = [];
  for (const t of times) {
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform1f(gl.getUniformLocation(pr, 'iTime'), t);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    out.push(c.toDataURL('image/png'));
  }
  return {frames: out};
};
</script>"""


def load_palette(path: Path | None, name: str | None) -> dict[str, str]:
    if not path:
        return {}
    sets = json.loads(path.read_text(encoding="utf-8"))
    if name not in sets:
        raise ValueError(f"palette set '{name}' not in {path.name} (has: {', '.join(k for k in sets if not k.startswith('_'))})")
    for key, value in sets[name].items():
        if not NAME.fullmatch(key):
            raise ValueError(f"palette {name}.{key}: names are UPPER_CASE")
        pixel.rgb(value)
    return dict(sets[name])


def parse_defines(pairs: list[str]) -> dict[str, float]:
    """--define NAME=NUMBER, e.g. INK_W=0.014 to bake a shader with an ink outline."""
    defines = {}
    for pair in pairs:
        key, _, value = pair.partition("=")
        if not NAME.fullmatch(key) or not re.fullmatch(r"-?\d+(\.\d+)?", value):
            raise ValueError(f"--define {pair!r}: need UPPER_CASE=number")
        defines[key] = float(value)
    return defines


def glsl_source(shader: Path, palette: dict[str, str], defines: dict[str, float]) -> str:
    lines = [f"#define {k} {v}" for k, v in defines.items()]
    for key, value in palette.items():
        r, g, b = (c / 255 for c in pixel.rgb(value))
        lines.append(f"#define {key} vec3({r:.4f},{g:.4f},{b:.4f})")
    common = shader.with_name("common.glsl")  # shared helpers next to the shader, if any
    return ("".join(line + "\n" for line in lines) + (common.read_text(encoding="utf-8") if common.is_file() else "")
            + "#line 1\n" + shader.read_text(encoding="utf-8"))


def serve(route, scene_dir: Path):
    """Answers the page's requests from this folder (/...) and the scene's folder (/scene/...); blocks the rest."""
    url = route.request.url
    if not url.startswith(ORIGIN + "/"):
        return route.abort()
    path = url[len(ORIGIN) + 1:].split("?", 1)[0]
    root, rel = (scene_dir, path[len("scene/"):]) if path.startswith("scene/") else (HERE, path)
    file = (root / rel).resolve()
    if not file.is_file() or not file.is_relative_to(root):
        return route.fulfill(status=404, body="not found")
    kind = "text/javascript" if file.suffix in (".js", ".mjs") else mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    route.fulfill(status=200, body=file.read_bytes(), headers={"Content-Type": kind})


def render(source: Path, palette: dict[str, str], defines: dict[str, float], size: tuple[int, int],
           times: list[float], duration: float) -> tuple[list[Image.Image], list[Image.Image] | None]:
    """The frames, and for a Three.js scene the same frames' bare-light pass (layer 1; three_page.html)."""
    width, height = size
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            page = browser.new_context().new_page()
            page.route("**/*", lambda route: serve(route, source.parent))
            if source.suffix == ".glsl":
                page.set_content(GLSL_PAGE)
                res = page.evaluate("([s, w, h, t, d]) => window.runGlsl(s, w, h, t, d)",
                                    [glsl_source(source, palette, defines), width, height, times, duration])
            else:
                page.goto(f"{ORIGIN}/three_page.html")
                page.wait_for_function("window.runThree !== undefined")
                res = page.evaluate("([f, w, h, t, d, p, x]) => window.runThree(f, w, h, t, d, p, x)",
                                    [source.name, width, height, times, duration, palette, defines])
        finally:
            browser.close()
    if "error" in res:
        raise RuntimeError(res["error"])

    def decode(urls: list[str]) -> list[Image.Image]:
        return [Image.open(io.BytesIO(base64.b64decode(u.split(",", 1)[1]))).convert("RGBA") for u in urls]

    return decode(res["frames"]), (decode(res["bare"]) if res.get("bare") else None)


def border_alpha(frame: Image.Image, width: int) -> int:
    a = np.asarray(frame.getchannel("A"))
    return int(max(a[:width].max(), a[-width:].max(), a[:, :width].max(), a[:, -width:].max()))


def sheet_of(frames: list[Image.Image], columns: int) -> Image.Image:
    w, h = frames[0].size
    rows = -(-len(frames) // columns)
    sheet = Image.new("RGBA", (columns * w, rows * h), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.paste(f, ((i % columns) * w, (i // columns) * h))
    return sheet


def preview(cores: list[Image.Image], glows: list[Image.Image] | None, glow_pad: int, zoom: float) -> Image.Image:
    """Every frame over each background, drawn the way the game layers them: the soft glow (stretched back to its
    padded art size) behind, the core over it."""
    w, h = cores[0].size
    tile_w, tile_h = w + 2 * glow_pad, h + 2 * glow_pad
    thumb = (round(tile_w * zoom), round(tile_h * zoom))
    out = Image.new("RGBA", (len(cores) * thumb[0], thumb[1] * len(PREVIEW_BACKGROUNDS)), (0, 0, 0, 255))
    for row, bg in enumerate(PREVIEW_BACKGROUNDS):
        for i, core in enumerate(cores):
            tile = Image.new("RGBA", (tile_w, tile_h), bg)
            if glows:
                tile.alpha_composite(glows[i].resize((tile_w, tile_h), Image.BILINEAR))
            tile.alpha_composite(core, (glow_pad, glow_pad))
            resample = Image.NEAREST if glows else Image.LANCZOS
            out.paste(tile.resize(thumb, resample), (i * thumb[0], row * thumb[1]))
    return out


def check_sheet(frames: list[Image.Image], columns: int, what: str):
    w, h = frames[0].size
    rows = -(-len(frames) // columns)
    if columns * w > MAX_SHEET_PX or rows * h > MAX_SHEET_PX:
        raise RuntimeError(f"{what}: {len(frames)} frames of {w}x{h} px in {columns} columns exceed one {MAX_SHEET_PX} px sheet")


def bake(source: Path, out: Path, name: str, palette: dict[str, str], pset: str | None, frames_n: int, columns: int,
         cell: int, fps: float, loop: bool, defines: dict[str, float], pixel_size: tuple[int, int] | None,
         upscale: int, glow_blur: float, glow_gain: float, glow_pad: int, glow_scale: float) -> dict:
    duration = frames_n / fps
    times = [i / fps for i in range(frames_n)] + ([duration] if loop else [])
    render_size = (pixel_size[0] * SUPERSAMPLE, pixel_size[1] * SUPERSAMPLE) if pixel_size else (cell, cell)
    inked, bare = render(source, palette, defines, render_size, times, duration)
    frames = inked if bare is None else [Image.alpha_composite(i, b) for i, b in zip(inked, bare)]

    alpha = [np.asarray(f.getchannel("A"), dtype=np.float32) for f in frames]
    coverage = [round(float((a > 8).mean()), 3) for a in alpha[:frames_n]]
    if max(coverage) < 0.01:
        raise RuntimeError("all frames are empty")
    result = {"name": name, "frames": frames_n, "columns": columns, "fps": fps, "lifetime_s": round(duration, 3),
              "mode": "Loop" if loop else "OneShot", "palette": pset, "coverage": coverage}
    if loop:
        seam = np.abs(np.asarray(frames[frames_n], np.float32) - np.asarray(frames[0], np.float32)).mean()
        result["loop_seam_mae"] = round(float(seam), 2)
        if seam > 2.0:
            raise RuntimeError(f"loop doesn't meet itself: frame after the last differs from frame 1 by {seam:.1f}/255")
    elif coverage[0] < 0.01:
        raise RuntimeError("frame 1 is empty: low-memory phones show only frame 1")
    frames = frames[:frames_n]

    rows = -(-frames_n // columns)
    if pixel_size:
        if not palette or len(palette) > 8:
            raise RuntimeError("--pixel needs a palette set of 1 to 8 colours")
        made = [pixel.pixelate(inked[i], bare[i] if bare else None, pixel_size, palette) for i in range(frames_n)]
        art = [core for _, core in made]
        cores = [pixel.upscale(core, upscale) for core in art]
        glows = [pixel.glow(fill, glow_blur, glow_gain, glow_pad, glow_scale) for fill, _ in made]
        allowed = {pixel.rgb(v) for v in palette.values()}
        used = {c[:3] for core in art for _, c in core.getcolors(1 << 20) if c[3]}
        if used - allowed:
            raise RuntimeError(f"core uses colours outside the palette: {sorted(used - allowed)[:4]}")
        glow_edge = max(border_alpha(g, 1) for g in glows)
        if glow_edge > 8:
            raise RuntimeError(f"the glow reaches its padded frame's border (alpha {glow_edge}): raise --glow-pad")
        check_sheet(glows, columns, "glow")
        layers = {f"{name}.core": cores, f"{name}.glow": glows}
        w, h = pixel_size
        result.update(colors=len(used), glowCell=[w + 2 * glow_pad, h + 2 * glow_pad], glowScale=glow_scale)
    else:
        art, cores, glows = frames, frames, None
        layers = {name: frames}
        w, h = frames[0].size

    edge = max(border_alpha(f, 1 if pixel_size else 4) for f in art)
    if edge > 0:
        raise RuntimeError(f"a frame touches its cell border (alpha {edge}): the flipbook would bleed")
    check_sheet(cores, columns, "core")
    result.update(cellWidth=w, cellHeight=h, rows=rows, size=[columns * cores[0].width, rows * cores[0].height])

    out.mkdir(parents=True, exist_ok=True)
    for layer_name, layer_frames in layers.items():
        sheet_of(layer_frames, columns).save(out / f"{layer_name}.png")
    preview(art, glows, glow_pad if pixel_size else 0, 2 if pixel_size else 0.5).save(out / f"{name}_preview.png")
    if pixel_size:
        # What a game script needs to cut the sheets: cells in art pixels, the glow frame padded by glowPad on every side and stored at glowScale sheet pixels per art pixel.
        data = {"name": name, "image": f"{name}.core", "glow": f"{name}.glow", "cellWidth": w, "cellHeight": h,
                "columns": columns, "rows": rows, "frames": frames_n, "frameMs": round(1000 / fps),
                "glowPad": glow_pad, "glowScale": glow_scale, "source": f"{source.name}, palette {pset}"}
        (out / f"{name}.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return result


def frame_size(text: str) -> tuple[int, int]:
    """'128' (square) or '134x90' (width x height), in art pixels."""
    w, _, h = text.lower().partition("x")
    return int(w), int(h or w)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path, help="a .glsl shader or a .js Three.js scene")
    ap.add_argument("out", type=Path)
    ap.add_argument("--palette", type=Path, help="palette JSON (sets of NAME: #RRGGBB)")
    ap.add_argument("--set", dest="pset", help="which set in the palette file")
    ap.add_argument("--grid", type=int, default=4, choices=[2, 4, 8], help="Roblox particle grid: frames = grid^2")
    ap.add_argument("--frames", type=int, help="frame count (default grid^2)")
    ap.add_argument("--columns", type=int, help="frames per sheet row (default grid)")
    ap.add_argument("--cell", type=int, default=256, help="px per frame without --pixel")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--loop", action="store_true", help="seamless loop: checks the seam")
    ap.add_argument("--name", help="output file name (default: the palette set, else the source name)")
    ap.add_argument("--define", action="append", default=[], help="NAME=number, e.g. INK_W=0.014 (ink outline)")
    ap.add_argument("--suffix", default="", help="added to the output name, e.g. _ink")
    ap.add_argument("--pixel", type=frame_size, help="pixel-art mode: a frame in art px, 128 or 134x90")
    ap.add_argument("--upscale", type=int, default=1, help="--pixel: draw each core pixel as a K x K block")
    ap.add_argument("--glow-blur", type=float, default=3.0, help="--pixel: glow blur radius in art pixels")
    ap.add_argument("--glow-gain", type=float, default=1.6, help="--pixel: glow opacity multiplier")
    ap.add_argument("--glow-pad", type=int, default=10, help="--pixel: clear art px around the glow's frame")
    ap.add_argument("--glow-scale", type=float, default=0.5, help="--pixel: glow sheet px per art px")
    a = ap.parse_args()
    if bool(a.palette) != bool(a.pset):
        ap.error("--palette and --set go together")
    if a.source.suffix not in (".glsl", ".js"):
        ap.error("the source is a .glsl shader or a .js scene")
    name = (a.name or a.pset or a.source.stem) + a.suffix
    try:
        result = bake(a.source.resolve(), a.out, name, load_palette(a.palette, a.pset), a.pset, a.frames or a.grid ** 2,
                      a.columns or a.grid, a.cell, a.fps, a.loop, parse_defines(a.define), a.pixel, a.upscale,
                      a.glow_blur, a.glow_gain, a.glow_pad, a.glow_scale)
        print("BAKE_OK " + json.dumps(result))
    except Exception as e:  # report every failure on the one line callers read
        print(f"BAKE_FAIL {' '.join(str(e).split())}".encode("ascii", "replace").decode())
        sys.exit(1)


if __name__ == "__main__":
    main()
