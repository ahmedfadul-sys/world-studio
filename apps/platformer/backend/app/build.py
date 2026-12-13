"""يجمع كل شيء: الخط المركزي، شبكات المسار، الخلفية، الأرض/البحر، والعلامات بمواضعها العالمية."""
from __future__ import annotations
import base64
import numpy as np
from . import decor as decor_mod, geometry
from .schemas import Stage

MAX_DECOR_TRIS = 220_000


def _b64(a: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()


def marker_world(stage: Stage, cl: dict) -> list[dict]:
    out = []
    ids = {p.id: i for i, p in enumerate(stage.pieces)}
    for m in stage.markers:
        pi = ids.get(m.piece)
        if pi is None:
            continue
        sel = np.flatnonzero(cl["piece"] == pi)
        if len(sel) == 0:
            continue
        k = sel[int(round(m.t * (len(sel) - 1)))]
        p = cl["pos"][k] + cl["r"][k] * m.lateral_m + cl["u"][k] * m.up_m
        out.append({"id": m.id, "kind": m.kind, "label": m.label, "piece": m.piece, "pos": [float(x) for x in p], "forward": [float(x) for x in cl["f"][k]], "up": [float(x) for x in cl["u"][k]]})
    return out


def ground_mesh(stage: Stage, cl: dict, gy: float) -> dict | None:
    g = stage.ground
    if g.kind == "none" or len(cl["pos"]) == 0:
        return None
    lo, hi = cl["pos"][:, [0, 2]].min(0) - g.margin_m, cl["pos"][:, [0, 2]].max(0) + g.margin_m
    pos = np.array([[lo[0], gy, lo[1]], [lo[0], gy, hi[1]], [hi[0], gy, hi[1]], [hi[0], gy, lo[1]]], np.float32)
    uv = np.stack([pos[:, 0], pos[:, 2]], 1) / g.tile_m
    idx = np.array([[0, 1, 2], [0, 2, 3]], np.uint32)
    return {"pos": pos, "uv": uv.astype(np.float32), "idx": idx, "normal": np.tile(np.array([0, 1, 0], np.float32), (4, 1)),
            "meta": {"style": "ground", "part": g.kind, "surface": g.surface, "a": g.color_a, "b": g.color_b, "tile": g.tile_m, "rough": 0.25 if g.kind == "sea" else 0.95,
                     "alpha": g.alpha if g.kind == "sea" else 1.0}}


def build(stage: Stage, with_decor: bool = True) -> dict:
    cl = geometry.centerline(stage)
    track = geometry.build_track(stage, cl)
    gy = decor_mod.ground_level(stage, cl)
    ground = ground_mesh(stage, cl, gy)
    layers, tris, warn = {}, 0, []
    if with_decor:
        for layer in stage.decor:
            inst = decor_mod.place(stage, cl, layer, gy)
            if inst is None:
                continue
            m = decor_mod.layer_mesh(layer, inst)
            if tris + len(m["idx"]) > MAX_DECOR_TRIS:
                warn.append(f"طبقة الخلفية «{layer.id}» أُهملت: تجاوز حد {MAX_DECOR_TRIS:,} مثلث للخلفية")
                continue
            tris += len(m["idx"]); layers[layer.id] = m
    tri_track = int(sum(len(v["idx"]) for v in track.values()))
    return {"cl": cl, "track": track, "ground": ground, "decor": layers, "ground_y": gy, "markers": marker_world(stage, cl),
            "stats": {"length_m": float(cl["s"][-1]) if len(cl["s"]) else 0.0, "track_tris": tri_track, "decor_tris": tris, "samples": int(len(cl["pos"])),
                      "bbox_min": [float(x) for x in cl["pos"].min(0)] if len(cl["pos"]) else [0, 0, 0], "bbox_max": [float(x) for x in cl["pos"].max(0)] if len(cl["pos"]) else [0, 0, 0]},
            "warnings": warn}


def preview_payload(stage: Stage) -> dict:
    """JSON خفيف للمعاينة: شبكات base64 + عيّنات المسار (للاعب التجريبي والمخطط)."""
    b = build(stage)
    cl = b["cl"]
    mats = []
    for key, m in b["track"].items():
        mats.append({"key": key, "meta": m["meta"], "pos": _b64(m["pos"]), "normal": _b64(m["normal"]), "uv": _b64(m["uv"]), "idx": _b64(m["idx"].astype(np.uint32)), "n": int(len(m["pos"])), "tris": int(len(m["idx"]))})
    if b["ground"] is not None:
        g = b["ground"]
        mats.append({"key": "ground", "meta": g["meta"], "pos": _b64(g["pos"]), "normal": _b64(g["normal"]), "uv": _b64(g["uv"]), "idx": _b64(g["idx"].astype(np.uint32)), "n": 4, "tris": 2})
    dec = [{"id": k, "kind": next((l.kind for l in stage.decor if l.id == k), "tree"), "pos": _b64(m["pos"]), "color": _b64(m["color"]), "idx": _b64(m["idx"]), "n": int(len(m["pos"])), "count": m["count"]} for k, m in b["decor"].items()]
    k = max(1, len(cl["pos"]) // 3000)
    sub = slice(None, None, k)
    samples = {"pos": cl["pos"][sub].round(3).tolist(), "f": cl["f"][sub].round(4).tolist(), "u": cl["u"][sub].round(4).tolist(), "r": cl["r"][sub].round(4).tolist(),
               "width": cl["width"][sub].round(3).tolist(), "piece": cl["piece"][sub].tolist(), "t": cl["t"][sub].round(4).tolist(), "s": cl["s"][sub].round(3).tolist(),
               "solid": cl["solid"][sub].tolist()}
    return {"materials": mats, "decor": dec, "samples": samples, "markers": b["markers"], "stats": b["stats"], "warnings": b["warnings"], "ground_y": b["ground_y"]}
