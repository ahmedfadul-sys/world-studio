"""مناطق اللعب على المسار: يرسمها المستخدم كمقطع من مسافة إلى مسافة (متر على امتداد المسار) فتتوزع العناصر تلقائياً.

المسافة s هي طول الخط المركزي المتراكم (نفس s في عيّنات المعاينة)، فتعمل المناطق في وضعي القطع والرسم، وتبقى في مكانها إذا تغيّر شكل المسار قليلاً.
الأعداء والأخطار والنوابض ونقاط الحفظ تُوضع حيث توجد أرض فقط (لا فوق الفجوات)؛ الحلقات/العملات والعناصر تصح فوق الفجوات (قوس قفز).
"""
from __future__ import annotations
import math
import numpy as np
from .schemas import Stage, Zone

GROUND_ONLY = {"enemy", "hazard", "spring", "checkpoint"}
CHUNK_M = 16.0


def _interp(cl: dict, s: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float, bool]:
    S = cl["s"]
    k = int(np.clip(np.searchsorted(S, s) - 1, 0, len(S) - 2))
    a = 0.0 if S[k + 1] - S[k] < 1e-9 else float(np.clip((s - S[k]) / (S[k + 1] - S[k]), 0, 1))
    mix = lambda key: cl[key][k] * (1 - a) + cl[key][k + 1] * a
    f, u, r = mix("f"), mix("u"), mix("r")
    for v in (f, u, r):
        n = np.linalg.norm(v)
        if n > 1e-9:
            v /= n
    return mix("pos"), f, u, r, float(mix("width")), bool(cl["solid"][k] and cl["solid"][k + 1])


def _positions(z: Zone, length: float) -> list[tuple[float, float, float, float]]:
    """(مسافة على المنطقة 0..1، إزاحة جانبية، ارتفاع، مدى دورية) لكل عنصر حسب نمط التوزيع."""
    if z.pattern == "single":
        return [(0.0, z.lateral_m, z.up_m, min(z.patrol_m, 100.0) if z.patrol_m > 0 else 0.0)]
    rng = np.random.default_rng(z.seed)
    n = max(1, z.count)
    out = []
    for i in range(n):
        u = (i + 0.5) / n if z.pattern != "random" else float(rng.uniform(0.02, 0.98))
        lat, up, patrol = 0.0, z.up_m, 0.0
        if z.pattern == "zigzag":
            lat = z.spread_m * (1 if i % 2 == 0 else -1)
        elif z.pattern == "random":
            lat = float(rng.uniform(-z.spread_m, z.spread_m))
        elif z.pattern == "arc":
            up = z.up_m + math.sin(math.pi * u) * z.arc_height_m
        elif z.pattern == "patrol":
            lat = float(rng.uniform(-z.spread_m, z.spread_m)) if z.spread_m > 0 else 0.0
            patrol = min(z.patrol_m, max(2.0, length / n))
        elif z.pattern == "line":
            lat = 0.0
        out.append((u, lat, up, patrol))
    return out


def place(stage: Stage, cl: dict) -> list[dict]:
    """يُرجع المناطق بعناصرها (مواضع عالمية) ومقاطعها لرسم الأحجام (Area3D) في Godot."""
    if len(cl["pos"]) < 2:
        return []
    total = float(cl["s"][-1])
    res = []
    for z in stage.zones:
        s0, s1 = max(0.0, min(z.s0_m, z.s1_m)), min(total, max(z.s0_m, z.s1_m))
        single = z.pattern == "single"
        if single:
            s0 = s1 = min(max(z.s0_m, 0.0), total)
        info = {"id": z.id, "kind": z.kind, "label": z.label, "enemy_type": z.enemy_type, "pattern": z.pattern, "s0": s0, "s1": s1, "count": 1 if single else z.count, "items": [], "chunks": [], "skipped": 0, "outside": (z.s0_m > total + 0.5) if single else s1 - s0 < 0.5}
        if info["outside"]:
            res.append(info)
            continue
        length = s1 - s0
        for u, lat, up, patrol in _positions(z, length):
            p, f, uu, r, w, solid = _interp(cl, s0 + u * length)
            if z.kind in GROUND_ONLY and not solid:
                info["skipped"] += 1
                continue
            lat = float(np.clip(lat, -w / 2 + 0.5, w / 2 - 0.5)) if z.kind in GROUND_ONLY and w > 1.5 and not single else lat
            q = p + r * lat + uu * up
            info["items"].append({"pos": [round(float(x), 3) for x in q], "forward": [round(float(x), 4) for x in f], "up": [round(float(x), 4) for x in uu], "patrol_m": round(patrol, 2)})
        if single:
            p, f, uu, r, w, _ = _interp(cl, s0)
            info["chunks"].append({"pos": [round(float(x), 3) for x in p + r * z.lateral_m + uu * (z.height_m / 2)], "forward": [round(float(x), 4) for x in f], "up": [round(float(x), 4) for x in uu], "size": [4.0, round(z.height_m, 2), 4.0]})
            res.append(info)
            continue
        nch = max(1, math.ceil(length / CHUNK_M))
        for c in range(nch):
            a, b = s0 + length * c / nch, s0 + length * (c + 1) / nch
            p, f, uu, r, w, _ = _interp(cl, (a + b) / 2)
            info["chunks"].append({"pos": [round(float(x), 3) for x in p + uu * (z.height_m / 2)], "forward": [round(float(x), 4) for x in f], "up": [round(float(x), 4) for x in uu],
                                   "size": [round(b - a + 0.2, 2), round(z.height_m, 2), round(w + 2 * z.spread_m, 2)]})
        res.append(info)
    return res


def warnings(stage: Stage, placed: list[dict], total: float) -> list[str]:
    out = []
    for p in placed:
        zid = p["id"]
        if p["outside"]:
            out.append(f"المنطقة «{zid}» خارج المسار (طول المسار {total:.0f} م). حرّكها داخله.")
        elif p["skipped"]:
            out.append(f"المنطقة «{zid}»: {p['skipped']} عنصر لم يوضع لأنه وقع فوق فجوة (العناصر الأرضية لا توضع في الهواء).")
    return out
