"""Map styles for AzerothHDMap.

Every style only recolours / re-textures pixels. Nothing moves, so player
arrows, quest pins and flight points stay exactly where the game puts them.

Each style: fn(img: PIL RGB Image) -> PIL RGB Image (same size).
"""
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance, ImageOps

RNG_SEED = 1429  # fixed seed -> same paper texture every run


def _arr(img):
    return np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0


def _img(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB")


def _noise(w, h, scales=((8, 0.5), (32, 0.3), (128, 0.2)), seed=RNG_SEED):
    """Smooth multi-scale noise in 0..1 (cheap 'paper fibre' texture)."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    for div, weight in scales:
        sw, sh = max(2, w // div), max(2, h // div)
        small = Image.fromarray((rng.random((sh, sw)) * 255).astype(np.uint8), "L")
        out += np.asarray(small.resize((w, h), Image.BICUBIC), np.float32) / 255.0 * weight
    out -= out.min()
    return out / max(out.max(), 1e-6)


def _vignette(w, h, strength=0.6, power=2.5):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((x / w) - 0.5) ** 2 * 4 + ((y / h) - 0.5) ** 2 * 4) / np.sqrt(2)
    return 1.0 - strength * np.clip(d, 0, 1) ** power


def _luma(a):
    return a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114


# --------------------------------------------------------------------------
def vivid(img):
    """Brighter colours + local contrast. Closest to the original look."""
    img = ImageEnhance.Color(img).enhance(1.18)
    img = ImageEnhance.Contrast(img).enhance(1.08)
    return img.filter(ImageFilter.UnsharpMask(radius=max(4, img.width // 400), percent=40, threshold=0))


def parchment(img):
    """Old sepia map on aged paper with darkened, burnt edges."""
    a = _arr(img)
    h, w = a.shape[:2]
    l = _luma(a)
    sepia = np.stack([l * 1.05 + 0.16, l * 0.92 + 0.12, l * 0.70 + 0.04], -1)
    a = a * 0.35 + sepia * 0.65                      # keep a hint of the original colour
    paper = _noise(w, h)
    a *= (0.85 + 0.15 * paper)[..., None]             # paper fibres
    stains = _noise(w, h, ((3, 0.6), (10, 0.4)), seed=7)
    a *= (1 - 0.18 * np.clip(stains - 0.55, 0, 1) * 2.2)[..., None]  # tea stains
    v = _vignette(w, h, 0.6, 3.5)
    burn = np.clip((v - 0.25) / 0.75, 0, 1)
    a = a * v[..., None] + np.array([0.18, 0.09, 0.02]) * (1 - burn[..., None]) * 0.5
    return _img(a)


def ink(img):
    """Hand-inked adventurer's sketch: dark lines + light watercolour wash on paper."""
    w, h = img.size
    g = ImageOps.grayscale(img)
    r = max(1, w // 2500)
    # difference of gaussians -> clean pen lines
    dog = np.asarray(g.filter(ImageFilter.GaussianBlur(r)), np.float32) - \
          np.asarray(g.filter(ImageFilter.GaussianBlur(r * 3)), np.float32)
    lines = np.clip(1 - np.clip(-dog, 0, None) / 10.0, 0, 1)          # 1 = paper, 0 = ink
    lines = np.asarray(Image.fromarray((lines * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(r * 0.6)), np.float32) / 255
    wash = ImageEnhance.Color(img.filter(ImageFilter.GaussianBlur(r * 4))).enhance(0.55)
    wash = _arr(ImageOps.posterize(wash, 4))
    paper = np.array([0.95, 0.91, 0.80]) * (0.9 + 0.1 * _noise(w, h))[..., None]
    a = paper * (0.55 + 0.45 * wash)                                    # soft colour wash
    ink_col = np.array([0.16, 0.11, 0.08])
    a = a * lines[..., None] + ink_col * (1 - lines[..., None])
    return _img(a * _vignette(w, h, 0.35, 3.0)[..., None])


def night(img):
    """Moonlit map: cool blue darkness, warm lantern glow on bright landmarks."""
    a = _arr(img)
    h, w = a.shape[:2]
    l = _luma(a)
    moon = np.stack([l * 0.35, l * 0.55, l * 0.95], -1) ** 1.15
    a = a * 0.2 + moon * 0.8
    # Glow: towns / icons are the bright, warm, saturated spots of the original.
    src = _arr(img)
    warm = np.clip((src[..., 0] - src[..., 2] - 0.35) * 4, 0, 1) * np.clip((_luma(src) - 0.72) * 5, 0, 1)
    glow = Image.fromarray((warm * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(w / 450))
    glow = np.asarray(glow, np.float32)[..., None] / 255 * 1.6
    a = a + glow * np.array([1.0, 0.62, 0.22])
    return _img(a * _vignette(w, h, 0.55, 2.2)[..., None])


STYLES = {"vivid": vivid, "parchment": parchment, "ink": ink, "night": night}

# --------------------------------------------------------------------------
# Seasonal / themed styles
def _hsv(img):
    return np.asarray(img.convert("HSV"), np.float32) / 255.0


def _from_hsv(h):
    return Image.fromarray((np.clip(h, 0, 1) * 255 + 0.5).astype(np.uint8), "HSV").convert("RGB")


def _green_mask(img):
    """0..1: how 'grass green' each pixel is (hue ~ 60-160 deg, saturated)."""
    hsv = _hsv(img)
    hue = hsv[..., 0] * 360
    m = np.clip(1 - np.abs(hue - 95) / 45, 0, 1) * np.clip((hsv[..., 1] - 0.2) * 3, 0, 1)
    return np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(img.width / 800)), np.float32) / 255


def winter(img):
    """Winter Veil: grass turns to snow, everything cooler."""
    a = _arr(img)
    g = _green_mask(img)[..., None]
    l = _luma(a)[..., None]
    snow = np.clip(0.78 + l * 0.3, 0, 1) * np.array([0.93, 0.97, 1.0])
    cool = a * np.array([0.85, 0.93, 1.08])
    a = cool * (1 - g * 0.85) + snow * g * 0.85
    w, h = img.size
    sparkle = (_noise(w, h, ((2, 1.0),), seed=3) > 0.93).astype(np.float32)[..., None] * g * 0.25
    return _img(a + sparkle)


def autumn(img):
    """Harvest Festival / Hallow's End: green fields turn orange-red."""
    hsv = _hsv(img).copy()
    g = _green_mask(img)
    hsv[..., 0] = (hsv[..., 0] - g * (70 / 360)) % 1.0      # green -> orange
    hsv[..., 1] = np.clip(hsv[..., 1] * (1 + g * 0.25), 0, 1)
    out = _arr(_from_hsv(hsv))
    w, h = img.size
    return _img(out * _vignette(w, h, 0.35, 2.5)[..., None] * np.array([1.04, 0.98, 0.9]))


def fel(img):
    """Burning Legion invasion: sickly fel-green land, dark scorched edges."""
    a = _arr(img)
    l = _luma(a)
    fel_ = np.stack([l * 0.45, l * 1.05 + 0.05, l * 0.25], -1)
    a = a * 0.2 + fel_ * 0.8
    w, h = img.size
    edges = np.asarray(ImageOps.grayscale(img).filter(ImageFilter.FIND_EDGES).filter(
        ImageFilter.GaussianBlur(w / 1200)), np.float32)[..., None] / 255
    a += edges * np.array([0.3, 1.0, 0.1]) * 0.9
    return _img(a * _vignette(w, h, 0.8, 1.8)[..., None])


def blueprint(img):
    """Gnomish engineer's blueprint: white lines on blue with a grid."""
    w, h = img.size
    g = ImageOps.grayscale(img)
    r = max(1, w // 2500)
    dog = np.asarray(g.filter(ImageFilter.GaussianBlur(r)), np.float32) - \
          np.asarray(g.filter(ImageFilter.GaussianBlur(r * 3)), np.float32)
    lines = np.clip(np.clip(-dog, 0, None) / 10.0, 0, 1)[..., None]
    base = np.array([0.07, 0.24, 0.48]) * (0.9 + 0.1 * _noise(w, h))[..., None]
    y, x = np.mgrid[0:h, 0:w]
    step = max(8, w // 40)
    grid = (((x % step) < max(1, w // 2000)) | ((y % step) < max(1, w // 2000))).astype(np.float32)[..., None]
    a = base + grid * 0.08 + lines * np.array([0.85, 0.92, 1.0])
    return _img(a)


def watercolor(img):
    """Soft watercolour painting with pigment pooling at the edges."""
    w, h = img.size
    small = img.resize((w // 3, h // 3), Image.LANCZOS)
    small = small.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.SMOOTH_MORE)
    base = small.resize((w, h), Image.BICUBIC)
    base = ImageEnhance.Color(base).enhance(1.15)
    a = _arr(base)
    edges = np.asarray(ImageOps.grayscale(base).filter(ImageFilter.FIND_EDGES).filter(
        ImageFilter.GaussianBlur(w / 1500)), np.float32)[..., None] / 255
    a = a * (1 - np.clip(edges * 2.5, 0, 0.5))                       # pigment pools darker at edges
    paper = (0.88 + 0.12 * _noise(w, h, ((4, 0.6), (16, 0.4))))[..., None]
    a = a * paper + (1 - paper) * 0.95
    return _img(a * 1.04)


def pixel(img):
    """Retro 16-bit: chunky pixels, limited palette."""
    w, h = img.size
    block = max(4, w // 400)
    small = img.resize((w // block, h // block), Image.BOX)
    small = small.quantize(48, method=Image.Quantize.MEDIANCUT).convert("RGB")
    return small.resize((w, h), Image.NEAREST)


def engraving(img):
    """Old copper-plate engraving: monochrome cross-hatching."""
    w, h = img.size
    l = _luma(_arr(img.filter(ImageFilter.GaussianBlur(max(1, w // 2000)))))
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    p = max(3, w // 1300)
    h1 = (np.sin((x + y) / p * np.pi) + 1) / 2
    h2 = (np.sin((x - y) / p * np.pi) + 1) / 2
    ink_ = ((h1 > 0.35 + l * 0.9) | ((l < 0.4) & (h2 > 0.3 + l * 1.6))).astype(np.float32)
    g = ImageOps.grayscale(img)
    dog = np.asarray(g.filter(ImageFilter.GaussianBlur(2)), np.float32) - np.asarray(g.filter(ImageFilter.GaussianBlur(6)), np.float32)
    ink_ = np.maximum(ink_ * 0.7, np.clip(-dog / 10, 0, 1))
    paper = np.array([0.94, 0.90, 0.82])
    a = paper * (1 - ink_[..., None] * 0.85) + np.array([0.12, 0.08, 0.06]) * ink_[..., None] * 0.85
    return _img(a * _vignette(w, h, 0.3, 3)[..., None])


STYLES.update({"winter": winter, "autumn": autumn, "fel": fel, "blueprint": blueprint,
               "watercolor": watercolor, "pixel": pixel, "engraving": engraving})
