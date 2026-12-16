"""Minimal BLP2 writer (DXT1 / BC1 + mipmaps) - WoW's native texture format.

A 1024x1024 tile: TGA 32-bit = 4 MB, BLP DXT1 with mipmaps ~ 0.7 MB.
"""
import struct
import etcpak
from PIL import Image


def _bc1(img):
    """RGBA PIL image (w,h multiples of 4) -> BC1 bytes."""
    w, h = img.size
    if w % 4 or h % 4:  # tiny mip levels: pad to a full 4x4 block
        pad = Image.new("RGBA", (max(4, (w + 3) // 4 * 4), max(4, (h + 3) // 4 * 4)))
        pad.paste(img, (0, 0))
        img, w, h = pad, pad.width, pad.height
    # Verified by round-trip decode: etcpak takes RGBA bytes as-is.
    return etcpak.compress_to_dxt1(img.tobytes(), w, h)


def save_blp_dxt1(img, path, mipmaps=True):
    img = img.convert("RGBA")
    w, h = img.size
    levels, cur = [], img
    while True:
        levels.append(_bc1(cur))
        if not mipmaps or (cur.width == 1 and cur.height == 1) or len(levels) == 16:
            break
        cur = cur.resize((max(1, cur.width // 2), max(1, cur.height // 2)), Image.LANCZOS)
    header_size = 4 + 4 + 4 + 8 + 16 * 4 * 2 + 256 * 4
    offsets, sizes, pos = [], [], header_size
    for data in levels:
        offsets.append(pos); sizes.append(len(data)); pos += len(data)
    offsets += [0] * (16 - len(offsets)); sizes += [0] * (16 - len(sizes))
    with open(path, "wb") as f:
        f.write(b"BLP2")
        f.write(struct.pack("<I", 1))                     # type: 1 = DXT/raw (not JPEG)
        f.write(struct.pack("<BBBB", 2, 0, 0, 1 if mipmaps else 0))  # DXT, no alpha, DXT1, mips
        f.write(struct.pack("<II", w, h))
        f.write(struct.pack("<16I", *offsets))
        f.write(struct.pack("<16I", *sizes))
        f.write(b"\0" * 1024)                             # unused palette
        for data in levels:
            f.write(data)
