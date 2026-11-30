"""تحسين موديل طبيعة للعالم الخفيف: تبسيط يحافظ على UV والمظهر، ثلاث درجات LOD، وخامات مصغّرة.

الناتج GLB واحد فيه ثلاث شبكات مسمّاة lod0/lod1/lod2 تتشارك المادة نفسها (فالخامات تُحمَّل مرة واحدة)، القاعدة عند y=0 والمركز عند x=z=0.
ميزانية المثلثات حسب النوع والجودة (4 جيجا ← low/medium). اللوحات الورقية (alpha) تُبسَّط بحذر كي لا تنثقب.
"""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np

# ميزانية LOD0 (مثلثات) لكل نوع وجودة، ونسب LOD1/LOD2 منها
BUDGET = {
    "tree":  {"low": 1200, "medium": 2000, "high": 3500},
    "rock":  {"low": 500,  "medium": 1000, "high": 2000},
    "plant": {"low": 250,  "medium": 500,  "high": 900},
    "other": {"low": 800,  "medium": 1500, "high": 2500},
}
LOD_RATIO = (1.0, 0.35, 0.1)
MIN_TRIS = 24
TEX_MAX = {"low": 512, "medium": 1024, "high": 1024}


class OptimizeError(Exception):
    pass


def _simplify(positions: np.ndarray, normals: np.ndarray | None, uv: np.ndarray | None, faces: np.ndarray, target_tris: int, protect: bool) -> np.ndarray:
    """يعيد faces مبسّطة (فهارس إلى نفس الرؤوس). meshoptimizer مع سمات (UV/Normal) إن توفر، وإلا تجميع رؤوس بسيط."""
    target_tris = max(MIN_TRIS, int(target_tris))
    if len(faces) <= target_tris:
        return faces
    try:
        import meshoptimizer as mo
        pos = np.ascontiguousarray(positions, np.float32)
        idx = np.ascontiguousarray(faces.reshape(-1), np.uint32)
        dst = np.zeros(len(idx), np.uint32)
        attrs, w = [], []
        if uv is not None:
            attrs.append(np.asarray(uv, np.float32)); w += [1.0, 1.0]
        if normals is not None:
            attrs.append(np.asarray(normals, np.float32)); w += [0.5, 0.5, 0.5]
        opts = mo.SIMPLIFY_LOCK_BORDER if protect else 0
        if attrs:
            n = mo.simplify_with_attributes(dst, idx, pos, np.ascontiguousarray(np.hstack(attrs), np.float32), np.asarray(w, np.float32), target_index_count=target_tris * 3, target_error=0.1, options=opts)
        else:
            n = mo.simplify(dst, idx, pos, target_index_count=target_tris * 3, target_error=0.1, options=opts)
        res = dst[:n].astype(np.int64).reshape(-1, 3)
        if len(res) > target_tris * 1.6:                      # لم يبلغ الهدف (قيد الخطأ): نسمح بالتبسيط الخشن لضمان الميزانية
            idx2 = np.ascontiguousarray(res.reshape(-1), np.uint32)
            dst2 = np.zeros(len(idx2), np.uint32)
            n2 = mo.simplify_sloppy(dst2, idx2, pos, target_index_count=target_tris * 3)
            res = dst2[:n2].astype(np.int64).reshape(-1, 3)
        return res if len(res) else faces
    except Exception:       # noqa: BLE001 — اختلاف إصدار meshoptimizer أو غيابه: احتياط بلا اعتماد
        return _cluster(positions, faces, target_tris)


def _cluster(positions: np.ndarray, faces: np.ndarray, target: int) -> np.ndarray:
    """احتياط بلا meshoptimizer: تجميع الرؤوس في شبكة، يُكبَّر حجم الخلية حتى نبلغ الهدف."""
    lo, hi = positions.min(0), positions.max(0)
    size = float((hi - lo).max()) or 1.0
    n = 64
    best = faces
    while n >= 2:
        cell = np.floor((positions - lo) / (size / n)).astype(np.int64)
        key = cell[:, 0] * 1000003 + cell[:, 1] * 1009 + cell[:, 2]
        _, inv = np.unique(key, return_inverse=True)
        f = inv[faces]
        ok = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
        # نعيد الفهارس الأصلية لأول رأس من كل مجموعة
        rep = np.zeros(inv.max() + 1, np.int64); rep[inv] = np.arange(len(inv))
        best = rep[f[ok]]
        if len(best) <= target:
            break
        n = int(n * 0.8)
    return best


def _compact(vertices, normals, uv, faces):
    used, inv = np.unique(faces.reshape(-1), return_inverse=True)
    return vertices[used], (normals[used] if normals is not None else None), (uv[used] if uv is not None else None), inv.reshape(-1, 3)


def _shrink(img, max_px: int):
    from PIL import Image
    if img is None or not hasattr(img, "size"):
        return img
    w, h = img.size
    m = max(w, h)
    if m <= max_px:
        return img
    k = max_px / m
    return img.resize((max(1, int(w * k)), max(1, int(h * k))), Image.LANCZOS)


def optimize_gltf(src: Path, dst: Path, kind: str, quality: str) -> dict:
    """يقرأ glTF (مع خاماته)، يبني LOD0..2 في GLB واحد، ويعيد تقريراً بالأرقام."""
    import trimesh
    if quality not in ("low", "medium", "high"):
        raise OptimizeError("جودة غير معروفة")
    try:
        scene = trimesh.load(str(src), force="scene")
    except Exception as e:  # noqa: BLE001
        raise OptimizeError(f"تعذّر قراءة الموديل: {e}") from e
    geoms = [g for g in scene.dump() if isinstance(g, trimesh.Trimesh) and len(g.faces)]     # dump يطبّق تحويلات العقد
    if not geoms:
        raise OptimizeError("الموديل بلا شبكات")
    total = sum(len(g.faces) for g in geoms)
    budget = BUDGET.get(kind, BUDGET["other"])[quality]
    # قاعدة الموديل على y=0 ومركزه على x=z=0
    allv = np.vstack([g.vertices for g in geoms])
    lo, hi = allv.min(0), allv.max(0)
    shift = np.array([-(lo[0] + hi[0]) / 2, -lo[1], -(lo[2] + hi[2]) / 2])
    out = trimesh.Scene()
    stats = []
    tex_px = TEX_MAX[quality]
    shrunk: dict = {}
    for li, ratio in enumerate(LOD_RATIO):
        target_total = max(MIN_TRIS, min(total, int(budget * ratio)))
        tris = verts = 0
        for gi, g in enumerate(geoms):
            share = max(MIN_TRIS // 2, int(round(target_total * len(g.faces) / total)))
            vis = g.visual
            uv = np.asarray(vis.uv, np.float32) if getattr(vis, "uv", None) is not None and len(vis.uv) == len(g.vertices) else None
            nrm = np.asarray(g.vertex_normals, np.float32)
            mat = getattr(vis, "material", None)
            alpha = bool(mat is not None and str(getattr(mat, "alphaMode", "") or "").upper() in ("MASK", "BLEND"))
            f = _simplify(np.asarray(g.vertices, np.float64), nrm, uv, np.asarray(g.faces, np.int64), share, protect=alpha)
            v2, n2, u2, f2 = _compact(np.asarray(g.vertices, np.float64) + shift, nrm, uv, f)
            m = trimesh.Trimesh(vertices=v2, faces=f2, vertex_normals=n2, process=False)
            if u2 is not None and mat is not None:
                key = id(mat)
                if key not in shrunk:
                    mm = mat.copy() if hasattr(mat, "copy") else mat
                    for attr in ("baseColorTexture", "metallicRoughnessTexture", "normalTexture", "occlusionTexture", "emissiveTexture"):
                        im = getattr(mm, attr, None)
                        if im is not None:
                            setattr(mm, attr, _shrink(im, tex_px))
                    shrunk[key] = mm
                m.visual = trimesh.visual.TextureVisuals(uv=u2, material=shrunk[key])
            out.add_geometry(m, node_name=f"lod{li}_{gi}", geom_name=f"lod{li}_{gi}")
            tris += len(f2); verts += len(v2)
        stats.append({"lod": li, "triangles": tris, "vertices": verts})
    data = out.export(file_type="glb")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    size = hi - lo
    H = float(size[1])
    col = {}
    if kind == "tree" and H > 0:
        V = allv + shift
        band = V[(V[:, 1] >= 0.05 * H) & (V[:, 1] <= min(0.2 * H, 2.5))]            # منطقة الجذع (قبل التاج)
        if len(band) < 8:                                                            # جذع بلا رؤوس وسطية (أسطوانة بسيطة): نأخذ أخفض الرؤوس
            band = V[V[:, 1] <= max(0.15 * H, 0.3)]
        if len(band) >= 8:
            rr = np.hypot(band[:, 0] - np.median(band[:, 0]), band[:, 2] - np.median(band[:, 2]))
            col = {"collider_radius_m": round(float(min(max(np.percentile(rr, 75), 0.15), 2.5)), 3), "collider_height_m": round(min(H, 8.0), 3)}
    return {**col, "kind": kind, "quality": quality, "source_triangles": int(total), "lods": stats, "glb_bytes": len(data),
            "height_m": round(float(size[1]), 3), "radius_m": round(float(max(size[0], size[2]) / 2), 3), "texture_max_px": tex_px}
