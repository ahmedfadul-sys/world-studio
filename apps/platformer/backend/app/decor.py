"""ديكور الخلفية الإجرائي (منخفض التعقيد): أشجار، نخيل، شجيرات، صخور، جبال، تلال، غيوم، أعمدة.
كل نوع شبكة وحدة (ارتفاع ≈ 1) بألوان رؤوس؛ توضع نسخها حول المسار بعيداً عن حافته."""
from __future__ import annotations
import math
import numpy as np
from scipy.spatial import cKDTree
from .schemas import DecorLayer, Stage


def _hexv(h: str) -> np.ndarray:
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float) / 255.0


def _cone(r: float, h: float, y0: float, seg: int = 8, r_top: float = 0.0):
    ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    ring0 = np.stack([r * np.cos(ang), np.full(seg, y0), r * np.sin(ang)], 1)
    ring1 = np.stack([r_top * np.cos(ang), np.full(seg, y0 + h), r_top * np.sin(ang)], 1)
    v = np.concatenate([ring0, ring1, [[0, y0, 0], [0, y0 + h, 0]]])
    f = []
    for i in range(seg):
        j = (i + 1) % seg
        f.append([i, seg + i, j])
        if r_top > 0:
            f.append([j, seg + i, seg + j])
            f.append([2 * seg + 1, seg + j, seg + i])
        f.append([2 * seg, i, j])
    return v, np.array(f)


def _ico(sub: int = 1):
    t = (1 + 5 ** 0.5) / 2
    v = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], float)
    f = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
                  [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]])
    v = v / np.linalg.norm(v, axis=1, keepdims=True)
    for _ in range(sub):
        cache, verts, faces = {}, list(v), []
        def mid(a, b):
            k = (min(a, b), max(a, b))
            if k not in cache:
                m = (verts[a] + verts[b]) / 2; verts.append(m / np.linalg.norm(m)); cache[k] = len(verts) - 1
            return cache[k]
        for a, b, c in f:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            faces += [[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]]
        v, f = np.array(verts), np.array(faces)
    return v, f


def _merge(parts):
    vs, fs, cs, n = [], [], [], 0
    for v, f, c in parts:
        vs.append(v); fs.append(f + n); cs.append(c); n += len(v)
    return np.concatenate(vs), np.concatenate(fs), np.concatenate(cs)


def _grad(v: np.ndarray, c0: np.ndarray, c1: np.ndarray, y0: float, y1: float) -> np.ndarray:
    t = np.clip((v[:, 1] - y0) / max(1e-6, y1 - y0), 0, 1)[:, None]
    return c0 * (1 - t) + c1 * t


def unit_mesh(kind: str, c1: np.ndarray, c2: np.ndarray, rng: np.random.Generator):
    """شبكة وحدة: ارتفاعها الكلي ≈ 1 وقاعدتها عند y=0. تعيد (رؤوس، أوجه، ألوان)."""
    brown = np.array([0.42, 0.28, 0.16])
    if kind == "tree":
        tv, tf = _cone(0.06, 0.35, 0.0, 6, 0.05)
        parts = [(tv, tf, np.tile(brown, (len(tv), 1)))]
        for r, h, y in ((0.30, 0.42, 0.22), (0.24, 0.38, 0.46), (0.16, 0.34, 0.68)):
            v, f = _cone(r, h, y, 8)
            parts.append((v, f, _grad(v, c1, c2, y, y + h)))
        return _merge(parts)
    if kind == "palm":
        parts, pos, lean = [], np.zeros(3), rng.uniform(-0.12, 0.12, 2)
        for i in range(6):
            r0, r1 = 0.045 - i * 0.004, 0.045 - (i + 1) * 0.004
            ang = np.linspace(0, 2 * np.pi, 6, endpoint=False)
            nxt = pos + np.array([lean[0] / 6, 0.62 / 6, lean[1] / 6])
            v = np.concatenate([pos + np.stack([r0 * np.cos(ang), np.zeros(6), r0 * np.sin(ang)], 1), nxt + np.stack([r1 * np.cos(ang), np.zeros(6), r1 * np.sin(ang)], 1)])
            f = []
            for k in range(6):
                j = (k + 1) % 6
                f += [[k, 6 + k, j], [j, 6 + k, 6 + j]]
            col = np.tile(np.array([0.55, 0.40, 0.24]) * (0.85 + 0.15 * (i % 2)), (12, 1))
            parts.append((v, np.array(f), col)); pos = nxt
        top = pos
        for k in range(8):
            a = 2 * np.pi * k / 8 + rng.uniform(-0.2, 0.2)
            d = np.array([math.cos(a), 0, math.sin(a)])
            pts = [top, top + d * 0.18 + [0, 0.10, 0], top + d * 0.34 + [0, 0.03, 0], top + d * 0.46 + [0, -0.12, 0]]
            wid = [0.0, 0.06, 0.05, 0.0]
            side = np.array([-d[2], 0, d[0]])
            v = []
            for p, w in zip(pts, wid):
                v += [p + side * w, p - side * w]
            f = [[0, 2, 1], [1, 2, 3], [2, 4, 3], [3, 4, 5], [4, 6, 5], [5, 6, 7]]
            f += [[a_, c_, b_] for a_, b_, c_ in f]                      # وجهان (يظهر من الجهتين)
            v = np.array(v)
            parts.append((v, np.array(f), _grad(v, c1, c2, top[1] - 0.12, top[1] + 0.1)))
        return _merge(parts)
    if kind in ("bush", "rock"):
        v, f = _ico(1)
        v = v.copy()
        if kind == "rock":
            v *= (0.75 + 0.5 * rng.random(len(v)))[:, None]
            v[:, 1] = np.maximum(v[:, 1], -0.35)
            v = v * np.array([1.0, 0.7, 1.0])
        else:
            v *= np.array([1.0, 0.65, 1.0]) * (0.9 + 0.2 * rng.random(len(v)))[:, None]
        v = v * 0.5
        v[:, 1] -= v[:, 1].min()
        v /= max(1e-6, v[:, 1].max())
        c = _grad(v, c1, c2, 0, 1)
        if kind == "rock":
            c = c * (0.8 + 0.4 * rng.random((len(v), 1)))
        return v, f, c
    if kind in ("mountain", "hill"):
        na, nr = 28, 7
        h_prof = (lambda r: (1 - r) ** 1.35) if kind == "mountain" else (lambda r: np.sqrt(np.clip(1 - r * r, 0, 1)))
        base_r = 2.4 if kind == "mountain" else 3.2
        v, ang = [[0.0, 1.0, 0.0]], np.linspace(0, 2 * np.pi, na, endpoint=False)
        noise = rng.random((nr, na))
        for ri in range(1, nr + 1):
            r = ri / nr
            for a in range(na):
                jit = (0.12 if kind == "mountain" else 0.03) * (noise[ri - 1, a] - 0.5)
                rr = r * base_r * (1 + 0.1 * (noise[(ri * 3) % nr, a] - 0.5))
                y = max(0.0, float(h_prof(r)) + jit * (1 - r) * 2)
                v.append([rr * math.cos(ang[a]), y, rr * math.sin(ang[a])])
        v = np.array(v)
        f = []
        for a in range(na):
            b = (a + 1) % na
            f.append([0, 1 + b, 1 + a])
            for ri in range(1, nr):
                o0, o1 = 1 + (ri - 1) * na, 1 + ri * na
                f += [[o0 + a, o0 + b, o1 + a], [o0 + b, o1 + b, o1 + a]]
        c = _grad(v, c1, c2, 0.0, 1.0)
        return v, np.array(f), c * (0.9 + 0.2 * rng.random((len(v), 1)))
    if kind == "cloud":
        parts = []
        for k in range(rng.integers(4, 7)):
            v, f = _ico(1)
            sc = rng.uniform(0.18, 0.32)
            v = v * np.array([sc * 1.5, sc * 0.8, sc]) + np.array([(k - 2) * 0.22 + rng.uniform(-0.05, 0.05), 0.12 + rng.uniform(0, 0.1), rng.uniform(-0.1, 0.1)])
            parts.append((v, f, _grad(v, c1, c2, 0.0, 0.5)))
        v, f, c = _merge(parts)
        v[:, 1] -= v[:, 1].min()
        return v / max(1e-6, v[:, 1].max()), f, c
    if kind == "pillar":
        parts = []
        for i, (w, h) in enumerate(((0.4, 0.15), (0.3, 0.72), (0.42, 0.13))):
            y0 = [0, 0.15, 0.87][i]
            v, f = _cone(w, h, y0, 4, w)
            v = v.copy()
            parts.append((v, f, _grad(v, c1, c2, 0, 1)))
        return _merge(parts)
    raise ValueError(kind)


FOOTPRINT = {"tree": 0.32, "palm": 0.5, "bush": 0.5, "rock": 0.5, "mountain": 2.4, "hill": 3.2, "cloud": 0.0, "pillar": 0.45}


def ground_level(stage: Stage, cl: dict) -> float:
    if stage.ground.level_m is not None:
        return float(stage.ground.level_m)
    if len(cl["pos"]) == 0:
        return -3.0
    d = np.array([stage.style_of(stage.pieces[int(p)])[1].wall_depth_m for p in cl["piece"]])
    return float(np.min(cl["pos"][:, 1] - d) - 1.5)


def place(stage: Stage, cl: dict, layer: DecorLayer, gy: float) -> dict | None:
    solid = np.flatnonzero(cl["solid"])
    if layer.count <= 0 or len(solid) == 0:
        return None
    rng = np.random.default_rng(layer.seed * 7919 + sum(map(ord, layer.kind)))
    xz = cl["pos"][solid][:, [0, 2]]
    tree = cKDTree(xz)
    n_try = layer.count * 10
    k = solid[rng.integers(0, len(solid), n_try)]
    side = {"both": rng.choice([-1, 1], n_try), "left": -np.ones(n_try), "right": np.ones(n_try), "around": np.zeros(n_try)}[layer.side]
    dist = rng.uniform(layer.dist_min_m, max(layer.dist_min_m + 0.1, layer.dist_max_m), n_try)
    r_h = cl["r"][k] * np.array([1, 0, 1]); r_h /= np.maximum(1e-6, np.linalg.norm(r_h, axis=1, keepdims=True))
    f_h = cl["f"][k] * np.array([1, 0, 1]); f_h /= np.maximum(1e-6, np.linalg.norm(f_h, axis=1, keepdims=True))
    if layer.side == "around":
        a = rng.uniform(0, 2 * np.pi, n_try)
        off = np.stack([np.cos(a), np.zeros(n_try), np.sin(a)], 1) * dist[:, None]
    else:
        off = r_h * (side * dist)[:, None] + f_h * rng.uniform(-6, 6, n_try)[:, None]
    p = cl["pos"][k] + off
    scale_all = layer.height_m * rng.uniform(layer.size_min, max(layer.size_min, layer.size_max), n_try)
    extent = scale_all * FOOTPRINT.get(layer.kind, 0.4)             # نصف قطر قاعدة الشكل: لا يجوز أن يغطي المسار
    d_path, _ = tree.query(p[:, [0, 2]])
    ok = (d_path >= layer.dist_min_m * 0.95) & (d_path >= extent * 0.9 + 4.0)
    p, k, scale = p[ok][:layer.count], k[ok][:layer.count], scale_all[ok][:layer.count]
    if len(p) == 0:
        return None
    if layer.anchor == "ground":
        p[:, 1] = gy + layer.y_offset_m
    elif layer.anchor == "track":
        p[:, 1] = cl["pos"][k][:, 1] + layer.y_offset_m
    else:
        p[:, 1] = cl["pos"][k][:, 1] + layer.y_offset_m + rng.uniform(0, 25, len(p))
    yaw = rng.uniform(0, 2 * np.pi, len(p))
    return {"pos": p, "scale": scale, "yaw": yaw, "rng_seed": int(rng.integers(0, 1 << 30))}


def layer_mesh(layer: DecorLayer, inst: dict) -> dict:
    c1, c2 = _hexv(layer.color), _hexv(layer.color2)
    variants = []
    for i in range(3):
        variants.append(unit_mesh(layer.kind, c1, c2, np.random.default_rng(inst["rng_seed"] + i)))
    V, F, C, n = [], [], [], 0
    for i, (p, s, yaw) in enumerate(zip(inst["pos"], inst["scale"], inst["yaw"])):
        v, f, c = variants[i % 3]
        wide = s * (1.0 if layer.kind not in ("cloud",) else 1.0)
        cy, sy = math.cos(yaw), math.sin(yaw)
        rot = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
        V.append((v * wide) @ rot.T + p); F.append(f + n); C.append(c * (0.92 + 0.16 * ((i * 37) % 7) / 7)); n += len(v)
    pos = np.concatenate(V).astype(np.float32)
    return {"pos": pos, "idx": np.concatenate(F).astype(np.uint32).reshape(-1, 3), "color": np.clip(np.concatenate(C), 0, 1).astype(np.float32), "count": len(inst["pos"])}
