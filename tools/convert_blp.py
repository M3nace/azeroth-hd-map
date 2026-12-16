#!/usr/bin/env python3
"""Convert existing Packs/<style>/*.tga tiles to compressed BLP (DXT1).
Originals are moved to $AHD_TOOLS/tga_backup/<style>/ (outside the game folder; AHD_TOOLS
defaults to ~/ahd-tools).

  convert_blp.py            # all styles
  convert_blp.py fantasy    # one style
"""
import os, pathlib, shutil, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from PIL import Image
from blp import save_blp_dxt1
import upscale_tiles as U

BACKUP = pathlib.Path(os.environ.get("AHD_TOOLS", "~/ahd-tools")).expanduser() / "tga_backup"


def one(tga):
    tga = pathlib.Path(tga)
    save_blp_dxt1(Image.open(tga), tga.with_suffix(".blp"))
    dst = BACKUP / tga.parent.name / tga.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(tga), dst)
    return tga.name


def main():
    styles = sys.argv[1:] or [d.name for d in U.PACKS.iterdir() if d.is_dir()]
    files = [str(f) for s in styles for f in sorted((U.PACKS / s).glob("*.tga"))]
    print(f"converting {len(files)} tiles in {', '.join(styles)}")
    with ProcessPoolExecutor() as ex:
        for i, _ in enumerate(ex.map(one, files, chunksize=8), 1):
            if i % 100 == 0:
                print(f"  {i}/{len(files)}", flush=True)
    U.write_manifest()


if __name__ == "__main__":
    main()
