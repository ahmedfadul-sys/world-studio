"""خامات إجرائية قابلة للتبليط (PNG 256px): checker, stripes, grass, stone, sand, wood, metal, ice, plain."""
from __future__ import annotations
import io
from functools import lru_cache
import numpy as np
from PIL import Image

SIZE = 256


def _rgb(h: str) -> np.ndarray:
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float) / 255.0


def _tnoise(seed: int, cells: int, size: int = SIZE) -> np.ndarray:
    """ضجيج قيمة دوري (يتبلّط بلا حدود ظاهرة)."""
    rng = np.random.default_rng(seed)
    g = rng.random((cells, cells))
    x = np.linspace(0, cells, size, endpoint=False)
    i0 = np.floor(x).astype(int); f = x - i0
    f = f * f * (3 - 2 * f)
    i1 = (i0 + 1) % cells
    a = g[np.ix_(i0, i0)]; b = g[np.ix_(i0, i1)]; c = g[np.ix_(i1, i0)]; d = g[np.ix_(i1, i1)]
    fx, fy = f[:, None], f[None, :]
    return (a * (1 - fy) + b * fy) * (1 - fx) + (c * (1 - fy) + d * fy) * fx


def _fbm(seed: int, base: int = 4, octs: int = 4) -> np.ndarray:
    out, amp, tot = np.zeros((SIZE, SIZE)), 1.0, 0.0
    for o in range(octs):
        out += amp * _tnoise(seed + o, base * 2 ** o)
        tot += amp; amp *= 0.5
    return out / tot


def make(surface: str, a: str, b: str) -> np.ndarray:
    ca, cb = _rgb(a), _rgb(b)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE] / SIZE
    n = _fbm(7, 4, 4)[..., None]
    fine = _tnoise(3, 64)[..., None]
    if surface == "checker":
        sq = ((np.floor(xx * 2) + np.floor(yy * 2)) % 2)[..., None]
        base = ca * (1 - sq) + cb * sq
        edge = np.minimum.reduce([xx * 2 % 1, 1 - xx * 2 % 1, yy * 2 % 1, 1 - yy * 2 % 1])[..., None]
        img = base * (0.9 + 0.2 * n) * (0.82 + 0.18 * np.clip(edge * 14, 0, 1))
    elif surface == "stripes":
        sq = (np.floor(yy * 4) % 2)[..., None]
        img = (ca * (1 - sq) + cb * sq) * (0.93 + 0.14 * n)
    elif surface == "grass":
        t = np.clip(n * 1.3 - 0.15, 0, 1)
        img = (ca * (1 - t) + cb * t) * (0.85 + 0.3 * fine)
    elif surface == "stone":
        rows = 4
        row = np.floor(yy * rows)
        off = (row % 2) * 0.5
        bx = (xx * 2 + off) % 1
        by = (yy * rows) % 1
        mortar = (np.minimum(bx, 1 - bx) < 0.03) | (np.minimum(by, 1 - by) < 0.05)
        rid = (np.floor(xx * 2 + off) + row * 7) % 5 / 5.0
        t = np.clip(0.35 * rid + 0.65 * n[..., 0], 0, 1)[..., None]
        img = (ca * (1 - t) + cb * t) * (0.9 + 0.2 * fine)
        img = np.where(mortar[..., None], img * 0.55, img)
    elif surface == "sand":
        t = np.clip(n * 1.2 - 0.1, 0, 1)
        img = (ca * (1 - t) + cb * t) * (0.93 + 0.14 * fine)
    elif surface == "wood":
        plank = np.floor(xx * 4)
        grain = _tnoise(11, 8)[..., None] * 0.5 + 0.5 * np.sin((yy * 18 + _tnoise(5, 4) * 4) * np.pi)[..., None] * 0.5
        t = np.clip(0.5 + 0.5 * grain, 0, 1) * (0.7 + 0.3 * ((plank * 37) % 5 / 5.0)[..., None])
        img = (ca * (1 - t) + cb * t)
        seam = (xx * 4 % 1 < 0.025)[..., None]
        img = np.where(seam, img * 0.5, img)
    elif surface == "metal":
        streak = _tnoise(23, 96)
        streak = np.repeat(streak[:1, :], SIZE, axis=0)[..., None]
        img = (ca * 0.5 + cb * 0.5) * (0.88 + 0.2 * streak) * (0.95 + 0.1 * n)
        panel = ((np.minimum(xx * 2 % 1, 1 - xx * 2 % 1) < 0.015) | (np.minimum(yy * 2 % 1, 1 - yy * 2 % 1) < 0.015))[..., None]
        img = np.where(panel, img * 0.6, img)
    elif surface == "ice":
        t = np.clip(n * 1.4 - 0.2, 0, 1)
        img = (ca * (1 - t) + cb * t) * (0.95 + 0.1 * fine)
    else:
        img = ca * (0.97 + 0.06 * fine)
    return np.clip(img, 0, 1)


@lru_cache(maxsize=256)
def png(surface: str, a: str, b: str) -> bytes:
    arr = (make(surface, a, b) * 255 + 0.5).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr, "RGB").save(buf, "PNG", optimize=False)
    return buf.getvalue()


def image(surface: str, a: str, b: str) -> Image.Image:
    return Image.open(io.BytesIO(png(surface, a, b))).convert("RGB")
