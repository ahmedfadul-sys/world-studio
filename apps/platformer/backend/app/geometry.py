"""هندسة المسار: تكامل إطار (أمام/أعلى/يمين) على قطع المسار ثم مسح (sweep) مقطع عرضي على طوله.
الإحداثيات: Y للأعلى، يبدأ المسار من (0,0,0) باتجاه +X. «يمين» = f × u. الدوران الموجب حول u = انعطاف لليسار."""
from __future__ import annotations
import math
import numpy as np
from .schemas import Piece, Stage, Style


def _rot(v: np.ndarray, axis: np.ndarray, ang: float) -> np.ndarray:
    c, s = math.cos(ang), math.sin(ang)
    return v * c + np.cross(axis, v) * s + axis * float(np.dot(axis, v)) * (1 - c)


def _smooth(t: np.ndarray | float):
    return t * t * (3 - 2 * t)


def piece_length(p: Piece) -> float:
    if p.kind == "arc":
        return max(0.5, p.radius_m * math.radians(abs(p.angle_deg)))
    if p.kind == "loop":
        return 2 * math.pi * p.radius_m
    return p.length_m


def total_length(stage: Stage) -> float:
    return sum(piece_length(p) for p in stage.pieces)


def centerline(stage: Stage, step: float | None = None) -> dict:
    """عيّنات الخط المركزي. كل عيّنة: pos, f, u (إطار مع الميلان الجانبي), r, width, piece (فهرس), t (0..1 داخل القطعة), s (طول متراكم), solid (False داخل فجوة)."""
    total = max(1.0, total_length(stage))
    step = step or float(min(2.0, max(0.4, total / 4000)))
    pos = np.zeros(3)
    f, u = np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])
    r = np.cross(f, u)
    rows: list[tuple] = []          # (pos, f, u, r, width, piece, t, bank, solid)
    s0 = 0.0
    for pi, p in enumerate(stage.pieces):
        L = piece_length(p)
        w0, w1 = p.width_m, (p.width_end_m if p.width_end_m is not None else p.width_m)
        n = max(2, int(math.ceil(L / step)))
        solid = p.kind != "gap"
        if p.kind == "loop":
            R = p.radius_m
            n = max(n, 24)
            shift = p.shift_m if abs(p.shift_m) > 1e-6 else max(2.0, w0 * 1.3)
            alpha = math.atan2(shift / (2 * math.pi), R)       # الحلزون الجانبي يميل المماس عند الطرفين بزاوية alpha
            P0, u0 = pos.copy(), u.copy()
            f0, r0 = _rot(f, u, alpha), _rot(r, u, alpha)    # نُدير الإطار ليصبح مماس الدخول والخروج = الاتجاه الأصلي بلا كسر
            for i in range(n + 1):
                th = 2 * math.pi * i / n
                pt = P0 + R * math.sin(th) * f0 + R * (1 - math.cos(th)) * u0 + (th / (2 * math.pi)) * shift * r0
                T = R * math.cos(th) * f0 + R * math.sin(th) * u0 + (shift / (2 * math.pi)) * r0
                T /= np.linalg.norm(T)
                up = -math.sin(th) * f0 + math.cos(th) * u0
                up = up - T * float(np.dot(up, T))
                up /= np.linalg.norm(up)
                rows.append((pt, T, up, np.cross(T, up), w0 + (w1 - w0) * i / n, pi, i / n, 0.0, True))
            pos = P0 + shift * r0
        else:
            ease = p.ease if p.ease is not None else (p.kind == "slope")
            yaw_total = math.radians(p.angle_deg) if p.kind == "arc" else 0.0
            pitch_total = math.radians(p.pitch_deg) if p.kind in ("arc", "slope", "straight") else 0.0
            if p.kind == "arc":
                n = max(n, int(math.ceil(abs(p.angle_deg) / 4.0)))
            ds = L / n
            for i in range(n + 1):
                t = i / n
                bank = p.bank_deg * float(_smooth(min(1.0, t / 0.25, (1 - t) / 0.25))) if p.bank_deg else 0.0
                rows.append((pos.copy(), f.copy(), u.copy(), r.copy(), w0 + (w1 - w0) * t, pi, t, bank, solid))
                if i == n:
                    break
                t0, t1 = i / n, (i + 1) / n
                wgt = (float(_smooth(t1)) - float(_smooth(t0))) if ease else (t1 - t0)
                dyaw, dpitch = yaw_total * wgt, pitch_total * wgt
                for half in (0, 1):
                    if dyaw:
                        f, r = _rot(f, u, dyaw / 2), _rot(r, u, dyaw / 2)
                    if dpitch:
                        f, u = _rot(f, r, dpitch / 2), _rot(u, r, dpitch / 2)
                    if half == 0:
                        pos = pos + f * ds
                f, u, r = f / np.linalg.norm(f), u / np.linalg.norm(u), np.cross(f, u)
    if not rows:
        z = np.zeros((0, 3))
        return {"pos": z, "f": z, "u": z, "r": z, "width": np.zeros(0), "piece": np.zeros(0, int), "t": np.zeros(0), "s": np.zeros(0), "solid": np.zeros(0, bool), "step": step}
    pos_a = np.array([x[0] for x in rows]); f_a = np.array([x[1] for x in rows]); u_a = np.array([x[2] for x in rows]); r_a = np.array([x[3] for x in rows])
    bank = np.radians(np.array([x[7] for x in rows]))
    cb, sb = np.cos(bank)[:, None], np.sin(bank)[:, None]       # ميلان جانبي: تدوير (u, r) حول f
    u_b = u_a * cb - r_a * sb
    r_b = r_a * cb + u_a * sb
    seg = np.linalg.norm(np.diff(pos_a, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    return {"pos": pos_a, "f": f_a, "u": u_b, "r": r_b, "width": np.array([x[4] for x in rows]), "piece": np.array([x[5] for x in rows], int),
            "t": np.array([x[6] for x in rows]), "s": s, "solid": np.array([x[8] for x in rows], bool), "step": step}


class MeshAcc:
    """يجمع مثلثات لكل خامة."""
    def __init__(self):
        self.d: dict[str, dict] = {}

    def add(self, key: str, pos: np.ndarray, uv: np.ndarray, idx: np.ndarray, meta: dict):
        e = self.d.setdefault(key, {"pos": [], "uv": [], "idx": [], "n": 0, "meta": meta})
        e["pos"].append(pos); e["uv"].append(uv); e["idx"].append(idx + e["n"]); e["n"] += len(pos)

    def finish(self) -> dict:
        out = {}
        for k, e in self.d.items():
            pos = np.concatenate(e["pos"]).astype(np.float32); uv = np.concatenate(e["uv"]).astype(np.float32); idx = np.concatenate(e["idx"]).astype(np.uint32)
            out[k] = {"pos": pos, "uv": uv, "idx": idx.reshape(-1, 3), "meta": e["meta"]}
            out[k]["normal"] = vertex_normals(pos, out[k]["idx"])
        return out


def vertex_normals(pos: np.ndarray, tri: np.ndarray) -> np.ndarray:
    a, b, c = pos[tri[:, 0]].astype(np.float64), pos[tri[:, 1]].astype(np.float64), pos[tri[:, 2]].astype(np.float64)
    fn = np.cross(b - a, c - a)
    n = np.zeros((len(pos), 3))
    for k in range(3):
        np.add.at(n, tri[:, k], fn)
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    ln[ln < 1e-12] = 1
    return (n / ln).astype(np.float32)


def sweep(cl: dict, idx: np.ndarray, profile: list[tuple], uvmode: str, tile: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """يمسح مقطعاً (قائمة نقاط (lat_frac, lat_abs, up_abs)، كل زوج متتالٍ = ضلع) على العيّنات idx.
    الترتيب الصحيح للأضلاع: P × f = الاتجاه الخارجي (راجع التعليق في الوحدة). كل ضلع بذُراه الخاصة (لا مشاركة) لتبقى الحواف حادة."""
    pos, f, u, r, w, s = cl["pos"][idx], cl["f"][idx], cl["u"][idx], cl["r"][idx], cl["width"][idx], cl["s"][idx]
    n = len(idx)
    P, UV, I = [], [], []
    base = 0
    for (a, b) in zip(profile[:-1], profile[1:]):
        for pt in (a, b):
            lat = pt[0] * w / 2 + pt[1]
            P.append(pos + r * lat[:, None] + u * pt[2])
            if uvmode == "top":
                UV.append(np.stack([lat / tile, s / tile], axis=1))
            else:
                UV.append(np.stack([s / tile, np.full(n, pt[2]) / tile], axis=1))
        i = np.arange(n - 1)
        a0, b0 = base + i, base + n + i
        a1, b1 = a0 + 1, b0 + 1
        I.append(np.stack([a0, b0, a1], 1)); I.append(np.stack([b0, b1, a1], 1))
        base += 2 * n
    return np.concatenate(P), np.concatenate(UV), np.concatenate(I)


def cap(cl: dict, i: int, depth: float, forward: bool, tile: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """غطاء مستطيل المقطع عند نهاية قطعة صلبة (يغلق الجسم). forward=True يواجه +f."""
    pos, f, u, r, w = cl["pos"][i], cl["f"][i], cl["u"][i], cl["r"][i], float(cl["width"][i])
    pts = np.array([pos - r * w / 2, pos + r * w / 2, pos + r * w / 2 - u * depth, pos - r * w / 2 - u * depth])
    uv = np.array([[-w / 2, 0], [w / 2, 0], [w / 2, -depth], [-w / 2, -depth]]) / tile
    tri = np.array([[0, 1, 2], [0, 2, 3]])
    nrm = np.cross(pts[1] - pts[0], pts[2] - pts[0])
    if (np.dot(nrm, f) > 0) != forward:
        tri = tri[:, ::-1]
    return pts, uv, tri


def surface_runs(cl: dict) -> list[tuple[int, int, int]]:
    """مقاطع متصلة من العيّنات الصلبة داخل القطعة الواحدة: (piece, i0, i1)."""
    runs, n = [], len(cl["pos"])
    i = 0
    while i < n:
        if not cl["solid"][i]:
            i += 1; continue
        j = i
        while j + 1 < n and cl["solid"][j + 1] and cl["piece"][j + 1] == cl["piece"][i]:
            j += 1
        if j > i:
            runs.append((int(cl["piece"][i]), i, j))
        i = j + 1
    return runs


def build_track(stage: Stage, cl: dict) -> dict:
    """يبني شبكات المسار: لكل (نمط، جزء) شبكة منفصلة. الأجزاء: top, lip, wall, rail."""
    acc = MeshAcc()
    n_all = len(cl["pos"])
    for pi, i0, i1 in surface_runs(cl):
        piece = stage.pieces[pi]
        sname, st = stage.style_of(piece)
        idx = np.arange(i0, i1 + 1)
        lip = min(st.lip_width_m, float(cl["width"][idx].min()) / 2 - 0.05) if st.lip_width_m > 0 else 0.0
        d = st.wall_depth_m
        meta_top = {"style": sname, "part": "top", "surface": st.surface, "a": st.color_a, "b": st.color_b, "tile": st.tile_m, "rough": st.roughness}
        if lip > 0.01:
            prof = [(-1, lip, 0.0), (1, -lip, 0.0)]
            p, uv, ix = sweep(cl, idx, prof, "top", st.tile_m); acc.add(f"{sname}:top", p, uv, ix, meta_top)
            meta_lip = {"style": sname, "part": "lip", "surface": st.lip_surface, "a": st.lip_color_a, "b": st.lip_color_b, "tile": max(0.5, st.tile_m / 2), "rough": st.roughness}
            for prof in ([(-1, 0.0, 0.0), (-1, lip, 0.0)], [(1, -lip, 0.0), (1, 0.0, 0.0)]):
                p, uv, ix = sweep(cl, idx, prof, "top", meta_lip["tile"]); acc.add(f"{sname}:lip", p, uv, ix, meta_lip)
        else:
            p, uv, ix = sweep(cl, idx, [(-1, 0.0, 0.0), (1, 0.0, 0.0)], "top", st.tile_m); acc.add(f"{sname}:top", p, uv, ix, meta_top)
        if d > 0.01:
            meta_w = {"style": sname, "part": "wall", "surface": st.wall_surface, "a": st.wall_color_a, "b": st.wall_color_b, "tile": st.tile_m, "rough": st.roughness}
            for prof, mode in (([(1, 0.0, 0.0), (1, 0.0, -d)], "side"), ([(1, 0.0, -d), (-1, 0.0, -d)], "top"), ([(-1, 0.0, -d), (-1, 0.0, 0.0)], "side")):
                p, uv, ix = sweep(cl, idx, prof, mode, st.tile_m); acc.add(f"{sname}:wall", p, uv, ix, meta_w)
            if i0 == 0 or not cl["solid"][i0 - 1]:
                p, uv, ix = cap(cl, i0, d, False, st.tile_m); acc.add(f"{sname}:wall", p, uv, ix, meta_w)
            if i1 == n_all - 1 or not cl["solid"][i1 + 1]:
                p, uv, ix = cap(cl, i1, d, True, st.tile_m); acc.add(f"{sname}:wall", p, uv, ix, meta_w)
        if st.rail_height_m > 0.01:
            h, t = st.rail_height_m, 0.18
            meta_r = {"style": sname, "part": "rail", "surface": "metal", "a": st.rail_color, "b": st.rail_color, "tile": 1.0, "rough": 0.5}
            profs = [[(-1, 0.0, h), (-1, t, h), (-1, t, 0.0)], [(-1, 0.0, 0.0), (-1, 0.0, h)],
                     [(1, -t, h), (1, 0.0, h), (1, 0.0, 0.0)], [(1, -t, 0.0), (1, -t, h)]]
            for prof in profs:
                p, uv, ix = sweep(cl, idx, prof, "side", 1.0); acc.add(f"{sname}:rail", p, uv, ix, meta_r)
    return acc.finish()
