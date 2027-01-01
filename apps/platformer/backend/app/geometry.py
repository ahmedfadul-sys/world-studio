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


def _loop_rows(P0: np.ndarray, f: np.ndarray, u: np.ndarray, r: np.ndarray, R: float, shift: float, w0: float, w1: float, pi: int, n: int):
    """حلقة رأسية كاملة تبدأ عند P0 بإطار (f,u,r): حلزون جانبي بإزاحة shift؛ مماس الدخول والخروج = f (بلا كسر). يعيد (صفوف، نقطة الخروج)."""
    alpha = math.atan2(shift / (2 * math.pi), R)
    f0, r0 = _rot(f, u, alpha), _rot(r, u, alpha)
    rows = []
    for i in range(n + 1):
        th = 2 * math.pi * i / n
        pt = P0 + R * math.sin(th) * f0 + R * (1 - math.cos(th)) * u + (th / (2 * math.pi)) * shift * r0
        T = R * math.cos(th) * f0 + R * math.sin(th) * u + (shift / (2 * math.pi)) * r0
        T /= np.linalg.norm(T)
        up = -math.sin(th) * f0 + math.cos(th) * u
        up = up - T * float(np.dot(up, T))
        up /= np.linalg.norm(up)
        rows.append((pt, T, up, np.cross(T, up), w0 + (w1 - w0) * i / n, pi, i / n, 0.0, True))
    return rows, P0 + shift * r0


def _cr_segment(P0, P1, P2, P3, m: int) -> np.ndarray:
    """Catmull-Rom مركزي (alpha=0.5) بين P1 وP2: m عيّنة t∈[0,1) (بدون النهاية)."""
    def tj(ti, a, b):
        return ti + max(1e-6, float(np.linalg.norm(b - a))) ** 0.5
    t0 = 0.0; t1 = tj(t0, P0, P1); t2 = tj(t1, P1, P2); t3 = tj(t2, P2, P3)
    t = np.linspace(t1, t2, m, endpoint=False)[:, None]
    A1 = (t1 - t) / (t1 - t0) * P0 + (t - t0) / (t1 - t0) * P1
    A2 = (t2 - t) / (t2 - t1) * P1 + (t - t1) / (t2 - t1) * P2
    A3 = (t3 - t) / (t3 - t2) * P2 + (t - t2) / (t3 - t2) * P3
    B1 = (t2 - t) / (t2 - t0) * A1 + (t - t0) / (t2 - t0) * A2
    B2 = (t3 - t) / (t3 - t1) * A2 + (t - t1) / (t3 - t1) * A3
    return (t2 - t) / (t2 - t1) * B1 + (t - t1) / (t2 - t1) * B2


def _frames(f: np.ndarray, bank_deg: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    r = np.cross(f, np.array([0.0, 1.0, 0.0]))
    bad = np.linalg.norm(r, axis=1) < 1e-6
    r[bad] = np.array([0.0, 0.0, 1.0])
    r /= np.linalg.norm(r, axis=1, keepdims=True)
    u0 = np.cross(r, f)
    b = np.radians(bank_deg)
    cb, sb = np.cos(b)[:, None], np.sin(b)[:, None]
    return u0 * cb - r * sb, r * cb + u0 * sb


def _chain_rows(nodes: list[dict], phantom: np.ndarray | None, closed: bool, step: float) -> dict:
    """سلسلة نقاط متصلة بمنحنى Catmull-Rom مركزي. كل عقدة: pos, w, bank, seg (فهرس القطعة الخارجة منها), gap."""
    n = len(nodes)
    P = np.array([x["pos"] for x in nodes], float)
    nseg = n if closed else n - 1
    dpos, dseg, dt = [], [], []
    for i in range(nseg):
        a, b = P[i], P[(i + 1) % n]
        p0 = P[(i - 1) % n] if (closed or i > 0) else (phantom if phantom is not None else 2 * a - b)
        p3 = P[(i + 2) % n] if (closed or i + 2 < n) else 2 * b - a
        m = max(4, int(math.ceil(float(np.linalg.norm(b - a)) * 1.15 / step)))
        dpos.append(_cr_segment(p0, a, b, p3, m)); dseg.append(np.full(m, i)); dt.append(np.linspace(0, 1, m, endpoint=False))
    dense = np.concatenate(dpos + [P[nseg % n][None, :]])
    seg_i = np.concatenate(dseg + [np.array([nseg - 1])]); t_i = np.concatenate(dt + [np.array([1.0])])
    N = len(dense)
    if closed:
        tan = np.roll(dense, -1, axis=0) - np.roll(dense, 1, axis=0)
        tan[0] = tan[-1] = dense[1] - dense[-2]
    else:
        tan = np.gradient(dense, axis=0)
    tan /= np.maximum(1e-9, np.linalg.norm(tan, axis=1, keepdims=True))
    idx, sg, tt = [], [], []
    for i in range(nseg):                                  # كل مقطع يبدأ بنقطته وينتهي بنقطة التالي (عيّنة المفصل مكرّرة)
        sel = np.flatnonzero((seg_i == i) & (t_i < 1.0))
        idx += list(sel) + [int(sel[-1]) + 1]; sg += [i] * (len(sel) + 1); tt += list(t_i[sel]) + [1.0]
    idx = np.minimum(np.array(idx), N - 1); sg = np.array(sg); tt = np.array(tt)
    w = np.array([x["w"] for x in nodes]); bk = np.array([x["bank"] for x in nodes]); sm = _smooth(tt); nx = (sg + 1) % n
    pos, f = dense[idx], tan[idx]
    u, r = _frames(f, bk[sg] * (1 - sm) + bk[nx] * sm)
    return {"pos": pos, "f": f, "u": u, "r": r, "width": w[sg] * (1 - sm) + w[nx] * sm,
            "piece": np.array([nodes[i]["seg"] for i in sg], int), "t": tt, "solid": ~np.array([nodes[i]["gap"] for i in sg])}


def centerline_spline(stage: Stage, step: float | None = None) -> dict:
    """مسار مرسوم: منحنى Catmull-Rom ناعم يمر بنقاط (x,y,z)، مع حلقات رأسية اختيارية عند نقاط محددة، وفجوات وعرض/ميلان لكل نقطة."""
    pts = stage.points
    n = len(pts)
    empty = {"pos": np.zeros((0, 3)), "f": np.zeros((0, 3)), "u": np.zeros((0, 3)), "r": np.zeros((0, 3)), "width": np.zeros(0), "piece": np.zeros(0, int), "t": np.zeros(0), "s": np.zeros(0), "solid": np.zeros(0, bool), "step": 1.0}
    if n < 2:
        return empty
    P = np.array([[p.x, p.y, p.z] for p in pts], float)
    loops = stage.loop_points()
    closed = stage.closed and n >= 3 and not loops
    nseg = n if closed else n - 1
    chord = sum(float(np.linalg.norm(P[(i + 1) % n] - P[i])) for i in range(nseg))
    step = step or float(min(2.0, max(0.4, chord * 1.1 / 4000)))
    base = n if stage.closed else n - 1
    rank = {i: base + k for k, i in enumerate(loops)}
    nodes = [{"pos": P[i], "w": pts[i].width_m, "bank": 0.0 if i in rank else pts[i].bank_deg, "seg": i, "gap": pts[i].gap_after, "loop": i in rank, "pt": i} for i in range(n)]
    if stage.closed and not closed:                        # مغلق مع حلقات: نعامله مفتوحاً وينتهي عند النقطة الأولى
        nodes.append({"pos": P[0], "w": pts[0].width_m, "bank": pts[0].bank_deg, "seg": n - 1, "gap": False, "loop": False, "pt": 0})
        nodes[n - 1]["seg"] = n - 1
    parts: list[dict] = []
    cur: list[dict] = []
    phantom = None
    for k, nd in enumerate(nodes):
        cur.append(nd)
        if not nd["loop"]:
            continue
        if len(cur) >= 2:
            ch = _chain_rows(cur, phantom, False, step); parts.append(ch)
            f, u, r = ch["f"][-1], ch["u"][-1], ch["r"][-1]
        else:
            nxt = nodes[k + 1]["pos"] - nd["pos"] if k + 1 < len(nodes) else np.array([1.0, 0.0, 0.0])
            f = nxt / max(1e-9, float(np.linalg.norm(nxt)))
            u, r = (x[0] for x in _frames(f[None, :], np.zeros(1)))
        p = pts[nd["pt"]]
        shift = p.loop_shift_m if abs(p.loop_shift_m) > 1e-6 else max(2.0, p.width_m * 1.3)
        m = max(24, int(math.ceil(2 * math.pi * p.loop_radius_m / min(step, 0.6))))
        rws, end = _loop_rows(nd["pos"], f, u, r, p.loop_radius_m, shift, p.width_m, p.width_m, rank[nd["pt"]], m)
        parts.append({"pos": np.array([x[0] for x in rws]), "f": np.array([x[1] for x in rws]), "u": np.array([x[2] for x in rws]), "r": np.array([x[3] for x in rws]),
                      "width": np.array([x[4] for x in rws]), "piece": np.full(len(rws), rank[nd["pt"]], int), "t": np.array([x[6] for x in rws]), "solid": np.ones(len(rws), bool)})
        if k + 1 >= len(nodes):
            cur = []
            break
        cur = [{**nd, "pos": end, "bank": 0.0, "loop": False}]
        nx = nodes[k + 1]["pos"]
        phantom = end - f * max(4.0, float(np.linalg.norm(nx - end)))
    if len(cur) >= 2:
        parts.append(_chain_rows(cur, phantom, closed, step))
    if not parts:
        return empty
    cat = {k: np.concatenate([q[k] for q in parts]) for k in ("pos", "f", "u", "r", "width", "piece", "t", "solid")}
    seglen = np.linalg.norm(np.diff(cat["pos"], axis=0), axis=1)
    cat["s"] = np.concatenate([[0.0], np.cumsum(seglen)])
    cat["step"] = step
    return cat


def crossings(cl: dict, stage: Stage, clearance_extra: float = 3.0) -> list[dict]:
    """تقاطعات المسار مع نفسه في المسقط الأفقي. تُعاد مع فرق الارتفاع، والحاجة لجسر إن كان الفرق أقل من سُمك + هامش."""
    solid = cl["solid"]
    idx = np.flatnonzero(solid)
    if len(idx) < 8:
        return []
    k = max(1, len(idx) // 1200)
    idx = idx[::k]
    P = cl["pos"][idx][:, [0, 2]]
    Y = cl["pos"][idx][:, 1]
    S = cl["s"][idx]
    W = cl["width"][idx]
    A, B = P[:-1], P[1:]
    out = []
    segs = stage.segs()
    for i in range(len(A) - 1):
        d1 = B[i] - A[i]
        d2 = B - A
        den = d1[0] * d2[:, 1] - d1[1] * d2[:, 0]
        w = A - A[i]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (w[:, 0] * d2[:, 1] - w[:, 1] * d2[:, 0]) / den
            u = (w[:, 0] * d1[1] - w[:, 1] * d1[0]) / den
        hit = np.flatnonzero((den != 0) & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1) & (np.abs(S[:-1] - S[i]) > (W[i] + W[:-1]) * 1.2 + 6))
        for j in hit:
            if j <= i:
                continue
            pt = A[i] + d1 * t[j]
            y1, y2 = float(Y[i] + (Y[i + 1] - Y[i]) * t[j]), float(Y[j] + (Y[j + 1] - Y[j]) * u[j])
            hi = i if y1 >= y2 else int(j)
            depth = max((stage.style_of(segs[int(cl["piece"][idx[x]])])[1].wall_depth_m for x in (i, int(j))), default=1.0)
            clear = depth + clearance_extra
            out.append({"s1": float(S[i]), "s2": float(S[j]), "x": float(pt[0]), "z": float(pt[1]), "y1": y1, "y2": y2, "dy": abs(y1 - y2), "need": clear, "bad": abs(y1 - y2) < clear,
                        "upper_piece": int(cl["piece"][idx[hi]]), "lower_y": min(y1, y2)})
    # دمج التقاطعات المتجاورة (نفس الموضع)
    merged = []
    for c in out:
        if not any(abs(c["x"] - m["x"]) < 4 and abs(c["z"] - m["z"]) < 4 and abs(c["s1"] - m["s1"]) < 20 for m in merged):
            merged.append(c)
    return merged


def centerline(stage: Stage, step: float | None = None) -> dict:
    if stage.mode == "spline":
        return centerline_spline(stage, step)
    return _centerline_pieces(stage, step)


def _centerline_pieces(stage: Stage, step: float | None = None) -> dict:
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
            shift = p.shift_m if abs(p.shift_m) > 1e-6 else max(2.0, w0 * 1.3)
            rws, pos = _loop_rows(pos, f, u, r, p.radius_m, shift, w0, w1, pi, max(n, 24))
            rows += rws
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
        piece = stage.segs()[pi]
        sname, st = stage.style_of(piece)
        idx = np.arange(i0, i1 + 1)
        lip = min(st.lip_width_m, float(cl["width"][idx].min()) / 2 - 0.05) if st.lip_width_m > 0 else 0.0
        d = st.wall_depth_m
        meta_top = {"style": sname, "part": "top", "surface": st.surface, "pack": st.pack, "a": st.color_a, "b": st.color_b, "tile": st.tile_m, "rough": st.roughness}
        if lip > 0.01:
            prof = [(-1, lip, 0.0), (1, -lip, 0.0)]
            p, uv, ix = sweep(cl, idx, prof, "top", st.tile_m); acc.add(f"{sname}:top", p, uv, ix, meta_top)
            meta_lip = {"style": sname, "part": "lip", "surface": st.lip_surface, "pack": st.lip_pack, "a": st.lip_color_a, "b": st.lip_color_b, "tile": max(0.5, st.tile_m / 2), "rough": st.roughness}
            for prof in ([(-1, 0.0, 0.0), (-1, lip, 0.0)], [(1, -lip, 0.0), (1, 0.0, 0.0)]):
                p, uv, ix = sweep(cl, idx, prof, "top", meta_lip["tile"]); acc.add(f"{sname}:lip", p, uv, ix, meta_lip)
        else:
            p, uv, ix = sweep(cl, idx, [(-1, 0.0, 0.0), (1, 0.0, 0.0)], "top", st.tile_m); acc.add(f"{sname}:top", p, uv, ix, meta_top)
        if d > 0.01:
            meta_w = {"style": sname, "part": "wall", "surface": st.wall_surface, "pack": st.wall_pack, "a": st.wall_color_a, "b": st.wall_color_b, "tile": st.tile_m, "rough": st.roughness}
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
