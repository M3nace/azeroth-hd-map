#!/usr/bin/env python3
"""Build AzerothHDMap style packs from map images.

Every pack lives in Packs/<style>/ and shows up in the in-game style menu.

1) Plain HD (AI upscale of the game's own map, from wow.export):
     upscale_tiles.py --map 1429 ~/wow.export/zones/Zone_12_Elwynn_Forest_ElwynnForest.png

2) A colour effect from tools/styles.py (winter, ink, night, ...):
     upscale_tiles.py --map 1429 --style winter --effect winter <wow.export image>

3) Your own redrawn art (e.g. made in ChatGPT from the wow.export image):
     upscale_tiles.py --map 1429 --style fantasy my_art.png --reference <wow.export image>
   --reference gives the exact size the game uses and checks that roads, rivers
   and towns are still in the same place (otherwise player/quest pins would be off).

Use `/ahd info` in game to get the map ID. Output: Packs/<style>/<map>_<layer>_<tile>.tga
and a regenerated Packs/Manifest.lua.
"""
import argparse, collections, math, os, pathlib, re, shutil, subprocess, sys, tempfile
from PIL import Image, ImageFilter

Image.MAX_IMAGE_PIXELS = None
HERE = pathlib.Path(__file__).resolve().parent
PACKS = HERE.parent / "Packs"
TILE_NAME = re.compile(r"^([a-z0-9]+)_(\d+)_(\d+)\.(tga|blp)$", re.I)
STYLE_NAME = re.compile(r"^[a-z0-9_]+$")
# Real-ESRGAN (realesrgan-ncnn-vulkan + models/): $AHD_TOOLS/realesrgan, default ~/ahd-tools, else PATH
ESRGAN_DIR = pathlib.Path(os.environ.get("AHD_TOOLS", "~/ahd-tools")).expanduser() / "realesrgan"
OPTS = {"model": "realesrgan-x4plus", "ai": True, "format": "blp"}


def map_key(m):
    """uiMapID stays a number; a zone name becomes a slug the addon matches by name
    ("Un'Goro Crater" -> "ungorocrater")."""
    m = str(m).strip()
    return m if m.isdigit() else re.sub(r"[^a-z0-9]", "", m.lower())


def find_esrgan():
    exe = ESRGAN_DIR / "realesrgan-ncnn-vulkan"
    if exe.exists():
        return exe, ESRGAN_DIR / "models"
    p = shutil.which("realesrgan-ncnn-vulkan")
    return (pathlib.Path(p), pathlib.Path(p).parent / "models") if p else (None, None)


def upscale_to(img, size):
    """Upscale img to exactly `size`. Real-ESRGAN (AI) 4x if available, then resize."""
    exe, models = find_esrgan()
    if OPTS["ai"] and exe:
        with tempfile.TemporaryDirectory() as d:
            src, dst = pathlib.Path(d, "in.png"), pathlib.Path(d, "out.png")
            img.convert("RGB").save(src)
            subprocess.run([str(exe), "-i", str(src), "-o", str(dst), "-n", OPTS["model"],
                            "-m", str(models), "-s", "4"], check=True, capture_output=True)
            out = Image.open(dst).convert("RGB")
            print(f"  AI upscaled with {OPTS['model']}")
    else:
        print("  (no AI upscaler found, using Lanczos)")
        out = img.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
    return out.resize(size, Image.LANCZOS) if out.size != size else out


def alignment_check(art, ref):
    """Median/worst shift in px (at reference size) between art and the real map."""
    import numpy as np
    def edges(i):
        return np.asarray(i.convert("L").filter(ImageFilter.GaussianBlur(2))
                          .filter(ImageFilter.FIND_EDGES), np.float32)
    A, B = edges(ref), edges(art.resize(ref.size, Image.LANCZOS))
    P, shifts = 96, []
    for y in range(P, ref.height - P, P):
        for x in range(P, ref.width - P, P):
            a = A[y - P // 2:y + P // 2, x - P // 2:x + P // 2]
            b = B[y - P // 2:y + P // 2, x - P // 2:x + P // 2]
            if a.std() < 3:
                continue
            c = np.fft.ifft2(np.fft.fft2(a - a.mean()) * np.conj(np.fft.fft2(b - b.mean()))).real
            dy, dx = np.unravel_index(c.argmax(), c.shape)
            dy, dx = (dy - P if dy > P // 2 else dy), (dx - P if dx > P // 2 else dx)
            shifts.append(math.hypot(dx, dy))
    shifts.sort()
    if not shifts:
        return 0.0, 0.0
    return shifts[len(shifts) // 2], shifts[int(len(shifts) * 0.9)]


def build(src, ref, mid, layer, tile, scale, style, effect, force, size=None):
    art = Image.open(src).convert("RGB")
    size = Image.open(ref).size if ref else (size or art.size)
    if ref:
        med, p90 = alignment_check(art, Image.open(ref).convert("RGB"))
        ok = med <= 2 and p90 <= 6
        print(f"  alignment vs game map: median {med:.1f}px, 90% {p90:.1f}px -> {'OK' if ok else 'TOO FAR OFF'}")
        if not ok and not force:
            raise SystemExit("  Pins would land in the wrong place. Regenerate the art closer to the original, "
                     "or pass --force to build anyway.")
    cols, rows = math.ceil(size[0] / tile), math.ceil(size[1] / tile)
    t = tile * scale
    print(f"{src.name}: game size {size[0]}x{size[1]} -> {cols}x{rows} = {cols*rows} tiles of {t}px, style '{style}'")
    up = upscale_to(art, (size[0] * scale, size[1] * scale))
    if effect:
        sys.path.insert(0, str(HERE))
        from styles import STYLES
        up = STYLES[effect](up)
        print(f"  effect '{effect}' applied")
    if OPTS.get("preview"):
        up.save(OPTS["preview"]); print(f"  preview saved: {OPTS['preview']}")
    out_dir = PACKS / style
    out_dir.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("RGBA", (cols * t, rows * t), (0, 0, 0, 0))
    canvas.paste(up, (0, 0))
    idx = 0
    for r in range(rows):
        for c in range(cols):
            idx += 1
            tile_img = canvas.crop((c * t, r * t, (c + 1) * t, (r + 1) * t))
            for old in out_dir.glob(f"{mid}_{layer}_{idx}.*"):
                old.unlink()                      # don't leave a stale tga/blp twin
            if OPTS["format"] == "blp":
                from blp import save_blp_dxt1
                save_blp_dxt1(tile_img, out_dir / f"{mid}_{layer}_{idx}.blp")
            else:
                tile_img.save(out_dir / f"{mid}_{layer}_{idx}.tga", format="TGA")
    print(f"ok map {mid} layer {layer}: {idx} tiles")


def write_manifest():
    """Rebuild the manifest from every Packs/<style>/*.tga."""
    data = collections.defaultdict(lambda: collections.defaultdict(dict))
    ext = {}
    for d in sorted(p for p in PACKS.iterdir() if p.is_dir()):
        kinds = {f.suffix.lower() for f in d.iterdir() if TILE_NAME.match(f.name)}
        if len(kinds) > 1:
            raise SystemExit(f"{d.name}: has both .tga and .blp tiles - convert or remove one kind")
        if kinds:
            ext[d.name] = kinds.pop()[1:]
        for f in d.iterdir():
            m = TILE_NAME.match(f.name)
            if m:
                mid, layer, tile = m.group(1).lower(), int(m.group(2)), int(m.group(3))
                data[d.name][mid][layer] = max(data[d.name][mid].get(layer, 0), tile)
    lines = ["-- Auto-generated by tools/upscale_tiles.py. Do not edit by hand.",
             "-- AHD_MANIFEST[style][uiMapID or zone-name slug][layer] = tile count",
             "AHD_MANIFEST = {"]
    for style in sorted(data):
        key = lambda k: f"[{k}]" if k.isdigit() else f'["{k}"]'
        maps = ", ".join(f"{key(mid)}={{ " + ", ".join(f"[{l}]={n}" for l, n in sorted(ls.items())) + " }"
                         for mid, ls in sorted(data[style].items(), key=lambda kv: (not kv[0].isdigit(), kv[0])))
        lines.append(f'  ["{style}"] = {{ {maps} }},')
    lines.append("}")
    lines.append("AHD_EXT = { " + ", ".join(f'["{s}"]="{e}"' for s, e in sorted(ext.items())) + " }")
    (PACKS / "Manifest.lua").write_text("\n".join(lines) + "\n")
    print(f"Manifest: styles {', '.join(sorted(data)) or '(none)'}. Restart the game to load new files.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=pathlib.Path, nargs="?", help="map image (wow.export or your own art)")
    ap.add_argument("--map", help="uiMapID or zone name, e.g. 1429 or \"Elwynn Forest\"")
    ap.add_argument("--size", help="game map size WxH when there is no --reference (default 1002x668)")
    ap.add_argument("--style", default="hd", help="pack name shown in game (a-z, 0-9, _)")
    ap.add_argument("--effect", help="colour effect from tools/styles.py, e.g. winter, ink, night")
    ap.add_argument("--reference", type=pathlib.Path,
                    help="the wow.export image: sets the game size and checks alignment of custom art")
    ap.add_argument("--force", action="store_true", help="build even if alignment check fails")
    ap.add_argument("--layer", type=int, default=1)
    ap.add_argument("--tile", type=int, default=256, help="tile size in the game (see /ahd info)")
    ap.add_argument("--scale", type=int, default=4, choices=(2, 3, 4))
    ap.add_argument("--model", default="realesrgan-x4plus",
                    choices=("realesrgan-x4plus", "realesrgan-x4plus-anime"))
    ap.add_argument("--no-ai", action="store_true", help="force plain Lanczos")
    ap.add_argument("--preview", type=pathlib.Path, help="also save the full styled image here")
    ap.add_argument("--format", choices=("blp", "tga"), default="blp",
                    help="blp = DXT1 compressed (~6x smaller, default), tga = lossless")
    ap.add_argument("--manifest-only", action="store_true", help="just rebuild Manifest.lua")
    a = ap.parse_args()
    OPTS.update(model=a.model, ai=not a.no_ai, preview=a.preview, format=a.format)
    PACKS.mkdir(exist_ok=True)
    if not a.manifest_only:
        if not a.src or not a.map:
            ap.error("need an image and --map <uiMapID>")
        if not STYLE_NAME.match(a.style):
            ap.error("--style must be lowercase letters, digits or _")
        size = tuple(map(int, (a.size or "1002x668").lower().split("x")))
        build(a.src, a.reference, map_key(a.map), a.layer, a.tile, a.scale, a.style, a.effect, a.force, size)
    write_manifest()


if __name__ == "__main__":
    main()
