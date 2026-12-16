#!/usr/bin/env python3
"""Check a redrawn map against the game's: draws the game's coastline (red) over the art.
Wherever the art's shore doesn't follow the red line, the redrawn land or sea is in the wrong place.
The averaged alignment check in build_all.py can miss these local errors (a missing bay, an extra cape).

  coast_check.py <art image> <game map png> <output png> [--zoom x0,y0,x1,y1]

--zoom crops (in game-map pixels) and enlarges, with the game's map on the left for comparison.
"""
import argparse

import numpy as np
from PIL import Image, ImageFilter


def land_mask(im):
    """Game maps: land is yellow/orange/green, sea grey-blue."""
    a = np.asarray(im.convert("HSV"), np.float32)
    h, s = a[..., 0], a[..., 1]
    m = ((h > 10) & (h < 60) & (s > 110)).astype(np.uint8) * 255
    return Image.fromarray(m).filter(ImageFilter.MedianFilter(7))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("art"); ap.add_argument("game"); ap.add_argument("out")
    ap.add_argument("--zoom", help="x0,y0,x1,y1 in game-map pixels")
    a = ap.parse_args()
    game = Image.open(a.game).convert("RGB")
    art = Image.open(a.art).convert("RGB").resize(game.size, Image.LANCZOS)
    edge = (land_mask(game).filter(ImageFilter.FIND_EDGES)
            .point(lambda v: 255 if v else 0).filter(ImageFilter.MaxFilter(3)))
    out = art.copy()
    out.paste((255, 0, 0), mask=edge)
    if a.zoom:
        box = tuple(int(v) for v in a.zoom.split(","))
        w, h = box[2] - box[0], box[3] - box[1]
        k = max(1, 750 // w)
        left = game.crop(box).resize((w * k, h * k), Image.LANCZOS)
        right = out.crop(box).resize((w * k, h * k), Image.LANCZOS)
        out = Image.new("RGB", (w * k * 2 + 10, h * k))
        out.paste(left, (0, 0)); out.paste(right, (w * k + 10, 0))
    out.save(a.out)
    print("saved", a.out)


if __name__ == "__main__":
    main()
