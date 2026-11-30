"""بيانات النثر للمعاينة والتصدير: حساب المواضع مرة واحدة، ثم تعبئتها بصيغة ثنائية مدمجة مقسّمة إلى قطع (Chunks).

الصيغة (.tfs): رأس 16 بايت «TFSC» + u32 إصدار(1) + u32 عدد النسخ + u32 عدد الأعمدة(5)، ثم float32 صغير النهاية لكل نسخة:
x, y, z, yaw_rad, scale. الإحداثيات نسبية لزاوية المرحلة الجنوبية الغربية (x شرق، y شمال، z ارتفاع) والنسخ مرتبة حسب القطعة؛
فتُقرأ كل قطعة بمدى متصل واحد (offset/count في index.json) لتغذية MultiMesh واحد لكل قطعة.
في Godot: Vector3(x, z, -y) ودوران حول Y بزاوية yaw_rad.
"""
from __future__ import annotations
import struct
from dataclasses import dataclass
from typing import List, Optional, Sequence

import numpy as np

from .buildinfo import generate_masks, ascii_slug
from .terrain import grid_axes, engine_for
from .scatter import place as scatter_place

MAGIC = b"TFSC"
COLS = 5
PREVIEW_CAP = 4000          # أقصى نسخ لكل نوع في المعاينة (يرفع التباعد بالتساوي بدل قصّ عشوائي)


CELL_M = {"tree": 64.0, "rock": 48.0, "bush": 32.0, "grass": 32.0, "prop": 48.0}      # حجم خلية MultiMesh = وحدة تبديل LOD (Godot يبدّل المستوى لكل MultiMeshInstance3D لا لكل نسخة)
LOD_RANGES = {"tree": (70, 200, 520), "rock": (45, 130, 320), "bush": (30, 80, 180), "grass": (12, 35, 80), "prop": (40, 120, 300)}   # مطابقة للمعاينة
RANGE_Q = {"low": 0.6, "medium": 1.0, "high": 1.3}


def nature_params(project, kind: str) -> dict:
    """مدى الرؤية لكل مستوى (يتبع جودة التصدير) وإعدادات الاهتزاز لهذا النوع."""
    from . import wind as wind_mod
    f = RANGE_Q.get(project.lighting.quality, 1.0)
    ref, amp = wind_mod.KIND.get(kind, (1.0, 0.0))
    mul = {"tree": project.wind.tree_sway, "bush": project.wind.bush_sway, "grass": project.wind.grass_sway}.get(kind, 0.0)
    return {"lod_ranges_m": [round(v * f, 1) for v in LOD_RANGES.get(kind, LOD_RANGES["tree"])], "ref_height_m": ref, "wind_amp": round(amp * mul, 4)}


def collider_params(sp, rep) -> dict:
    """أسطوانة تصادم اللاعب لنوع (شجرة: الجذع، صخرة: الجسم). تُنشأ في Godot لأقرب النسخ فقط (انظر nature_loader.gd)."""
    if not getattr(sp, "collide", True) or sp.kind not in ("tree", "rock") or not rep:
        return {"collider": None}
    h, rad = float(rep.get("height_m", 0) or 0), float(rep.get("radius_m", 0) or 0)
    if sp.kind == "tree":
        r = rep.get("collider_radius_m") or max(0.2, min(0.06 * h, 1.2))
        hh = rep.get("collider_height_m") or min(h, 8.0)
    else:
        r = rep.get("collider_radius_m") or 0.7 * rad
        hh = rep.get("collider_height_m") or 0.8 * h
    return {"collider": {"radius_m": round(float(r), 3), "height_m": round(float(max(hh, 0.3)), 3)}}


def impostor_params(sp, rep) -> dict:
    """صورة بعيدة (Billboard) تظهر بعد آخر مستوى LOD لحد 2.2× مداه، للأشجار والشجيرات التي رُسمت صورتها."""
    from . import models as models_mod
    if sp.kind not in ("tree", "bush") or not sp.model or not rep or not models_mod.has_impostor(sp.model):
        return {"impostor": None}
    return {"impostor": {"file": "impostor.png", "width_m": round(2 * float(rep.get("radius_m", 1)), 3), "height_m": round(float(rep.get("height_m", 1)), 3), "end_factor": 2.2}}


@dataclass
class SpeciesPoints:
    index: int
    sp: object
    pts: Optional[dict]
    note: Optional[str] = None


def compute(project, n: int = 257, cap: Optional[int] = None) -> List[SpeciesPoints]:
    """مواضع كل الأنواع على كامل العالم. cap يقلّص max_count لكل نوع (للمعاينة)."""
    out: List[SpeciesPoints] = []
    if not (project.scatter.enabled and project.scatter.species):
        return out
    w = project.world
    eng = engine_for(project, n)
    xs, ys = grid_axes(w.size_x_m, w.size_y_m, n)
    Z = eng.grid(xs, ys)
    _, dens = generate_masks(project, eng, Z, xs, ys)
    layer_d: dict = {}
    for zn in project.zones:
        if zn.id in dens:
            layer_d[zn.layer] = np.maximum(layer_d.get(zn.layer, 0.0), dens[zn.id])
    for i, sp in enumerate(project.scatter.species):
        d = layer_d.get(sp.layer)
        if d is None:
            out.append(SpeciesPoints(i, sp, None, "لا توجد منطقة نباتات بهذه الطبقة"))
            continue
        use = sp.model_copy(update={"max_count": min(sp.max_count, cap)}) if cap and sp.max_count > cap else sp
        pts = scatter_place(use, d, Z, xs, ys)
        out.append(SpeciesPoints(i, sp, pts, None if pts is not None else "لا مواضع صالحة (تحقق من الميل والارتفاع والكثافة)"))
    return out


def stack(pts: dict) -> np.ndarray:
    """مصفوفة (n,5) float32: x,y,z,yaw_rad,scale."""
    return np.stack([pts["x"], pts["y"], pts["z"], np.radians(pts["yaw_deg"]), pts["scale"]], axis=1).astype("<f4")


def select(pts: dict, region: Sequence[float], poly=None) -> np.ndarray:
    """نسخ داخل المستطيل (x0,y0,x1,y1) وداخل المضلع إن وُجد، بإحداثيات نسبية لزاوية المستطيل."""
    a = stack(pts)
    x0, y0, x1, y1 = region
    keep = (a[:, 0] >= x0) & (a[:, 0] < x1) & (a[:, 1] >= y0) & (a[:, 1] < y1)
    if poly:
        from .glb import _in_poly
        keep &= np.asarray(_in_poly(a[:, 0].astype(float), a[:, 1].astype(float), np.asarray(poly, float)), bool)
    a = a[keep].copy()
    a[:, 0] -= x0
    a[:, 1] -= y0
    return a


def pack_chunks(a: np.ndarray, chunk_m: float):
    """يرتّب (n,5) حسب القطعة ويعيد (bytes, chunks) حيث chunks = [{cx,cy,offset,count}]."""
    if len(a) == 0:
        return MAGIC + struct.pack("<III", 1, 0, COLS), []
    cs = max(float(chunk_m), 1.0)
    cx, cy = (a[:, 0] // cs).astype(np.int64), (a[:, 1] // cs).astype(np.int64)
    order = np.lexsort((cx, cy))
    a, cx, cy = a[order], cx[order], cy[order]
    key = cy * 1_000_003 + cx
    edges = np.flatnonzero(np.diff(key)) + 1
    starts = np.concatenate([[0], edges]); ends = np.concatenate([edges, [len(a)]])
    chunks = [{"cx": int(cx[s]), "cy": int(cy[s]), "offset": int(s), "count": int(e - s)} for s, e in zip(starts, ends)]
    return MAGIC + struct.pack("<III", 1, len(a), COLS) + a.astype("<f4").tobytes(), chunks


def unpack(data: bytes) -> np.ndarray:
    if data[:4] != MAGIC:
        raise ValueError("ليس ملف TFSC")
    ver, n, cols = struct.unpack("<III", data[4:16])
    return np.frombuffer(data, "<f4", count=n * cols, offset=16).reshape(n, cols)


def slug(sp, i: int) -> str:
    return f"{i:02d}_{ascii_slug(sp.id) or 'sp'}"
