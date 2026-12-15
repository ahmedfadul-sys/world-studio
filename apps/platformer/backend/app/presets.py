"""قوالب جاهزة (أنماط + خلفية + سماء) ومرحلة تجريبية."""
from __future__ import annotations
from .schemas import DecorLayer, Ground, Marker, Piece, Point, Sky, Stage, Style


def _d(**k):
    return DecorLayer(**k).model_dump()


THEMES: dict[str, dict] = {
    "green_hill": {
        "label": "تلال خضراء (مثل Green Hill)",
        "styles": {"main": Style(surface="checker", color_a="#7a4a24", color_b="#c79a5b", tile_m=2.0, lip_width_m=0.9, lip_surface="grass", lip_color_a="#3f9a2e", lip_color_b="#62c04a",
                                  wall_surface="checker", wall_color_a="#5a3519", wall_color_b="#7d5128", wall_depth_m=4.0),
                   "loop": Style(surface="stripes", color_a="#b4783a", color_b="#d9a35f", tile_m=3.0, lip_width_m=0.0, wall_surface="plain", wall_color_a="#8a5a2b", wall_color_b="#8a5a2b", wall_depth_m=0.8, rail_height_m=0.0)},
        "ground": Ground(kind="sea", color_a="#1f78b4", color_b="#3b9ad0", alpha=0.93),
        "sky": Sky(top="#3c7fd8", horizon="#bfe3f5", fog_color="#bfe3f5", fog_density=0.0014),
        "decor": [_d(id="palms", kind="palm", dist_min_m=12, dist_max_m=60, count=70, height_m=11, color="#2f9a3a", color2="#6fd04f", anchor="track", y_offset_m=-1.5, seed=3),
                  _d(id="bushes", kind="bush", dist_min_m=9, dist_max_m=40, count=60, height_m=2.2, color="#2c8a34", color2="#5ec04a", anchor="track", y_offset_m=-1.2, seed=5),
                  _d(id="hills", kind="hill", dist_min_m=70, dist_max_m=320, count=26, height_m=22, size_min=0.5, size_max=1.4, color="#3da63a", color2="#79d255", anchor="ground", seed=7),
                  _d(id="mountains", kind="mountain", dist_min_m=300, dist_max_m=800, count=22, height_m=130, size_min=0.6, size_max=1.3, color="#6f8fa8", color2="#c9d9e6", anchor="ground", seed=9),
                  _d(id="clouds", kind="cloud", side="around", dist_min_m=60, dist_max_m=520, count=26, height_m=14, size_min=0.7, size_max=1.8, color="#f4f8ff", color2="#dfe9f7", anchor="sky", y_offset_m=70, seed=11)],
    },
    "desert": {
        "label": "صحراء وآثار",
        "styles": {"main": Style(surface="stone", color_a="#b79a62", color_b="#d9c08a", tile_m=3.0, lip_width_m=0.5, lip_surface="sand", lip_color_a="#d9b873", lip_color_b="#ecd197",
                                  wall_surface="stone", wall_color_a="#8f7442", wall_color_b="#b69a63", wall_depth_m=5.0),
                   "loop": Style(surface="metal", color_a="#6b6f78", color_b="#8b909b", tile_m=2.0, lip_width_m=0.0, wall_surface="metal", wall_color_a="#555a63", wall_color_b="#6b6f78", wall_depth_m=0.7)},
        "ground": Ground(kind="ground", surface="sand", color_a="#d6b66c", color_b="#ecd197", tile_m=6.0, alpha=1.0),
        "sky": Sky(top="#5b9be0", horizon="#f3dcae", fog_color="#ecd5a6", fog_density=0.0024, sun_elevation_deg=62),
        "decor": [_d(id="rocks", kind="rock", dist_min_m=10, dist_max_m=70, count=60, height_m=4, size_min=0.5, size_max=2.2, color="#8b7a5a", color2="#b49f77", anchor="ground", seed=3),
                  _d(id="ruins", kind="pillar", dist_min_m=16, dist_max_m=90, count=30, height_m=14, size_min=0.6, size_max=1.6, color="#c8b078", color2="#e3d29c", anchor="ground", seed=4),
                  _d(id="dunes", kind="hill", dist_min_m=70, dist_max_m=380, count=24, height_m=16, size_min=0.6, size_max=1.5, color="#d4b46c", color2="#ecd197", anchor="ground", seed=6),
                  _d(id="mesas", kind="mountain", dist_min_m=300, dist_max_m=800, count=14, height_m=90, color="#b0804f", color2="#d9a96a", anchor="ground", seed=8),
                  _d(id="clouds", kind="cloud", side="around", dist_min_m=80, dist_max_m=550, count=10, height_m=12, color="#fff6e6", color2="#f1e3c9", anchor="sky", y_offset_m=90, seed=11)],
    },
    "snow": {
        "label": "جبال ثلجية",
        "styles": {"main": Style(surface="ice", color_a="#a9d6f0", color_b="#e8f6ff", tile_m=3.0, lip_width_m=0.6, lip_surface="plain", lip_color_a="#f4fbff", lip_color_b="#ffffff",
                                  wall_surface="stone", wall_color_a="#6a7f93", wall_color_b="#93a8bb", wall_depth_m=4.0),
                   "loop": Style(surface="metal", color_a="#7f93a8", color_b="#a9bbcc", tile_m=2.0, lip_width_m=0.0, wall_surface="metal", wall_color_a="#66788b", wall_color_b="#7f93a8", wall_depth_m=0.7)},
        "ground": Ground(kind="ground", surface="plain", color_a="#eef6fb", color_b="#ffffff", tile_m=8.0, alpha=1.0),
        "sky": Sky(top="#6f9fd0", horizon="#e4eef7", fog_color="#e4eef7", fog_density=0.0035, sun_elevation_deg=28),
        "decor": [_d(id="pines", kind="tree", dist_min_m=12, dist_max_m=80, count=90, height_m=12, size_min=0.6, size_max=1.5, color="#2a5d44", color2="#4f8a68", anchor="ground", seed=3),
                  _d(id="rocks", kind="rock", dist_min_m=10, dist_max_m=60, count=30, height_m=3.5, color="#6f7b86", color2="#a3adb6", anchor="ground", seed=4),
                  _d(id="peaks", kind="mountain", dist_min_m=250, dist_max_m=800, count=26, height_m=140, size_min=0.6, size_max=1.3, color="#7e93a8", color2="#ffffff", anchor="ground", seed=8),
                  _d(id="clouds", kind="cloud", side="around", dist_min_m=70, dist_max_m=520, count=16, height_m=13, color="#ffffff", color2="#e8eef6", anchor="sky", y_offset_m=80, seed=11)],
    },
}


def apply_theme(stage: Stage, theme: str) -> Stage:
    t = THEMES[theme]
    d = stage.model_dump()
    d["styles"] = {k: v.model_dump() for k, v in t["styles"].items()}
    d["ground"], d["sky"], d["decor"] = t["ground"].model_dump(), t["sky"].model_dump(), t["decor"]
    for p in d["pieces"]:
        if p["style"] not in d["styles"]:
            p["style"] = "main"
    return Stage(**d)


def sample_stage() -> Stage:
    """مرحلة تجريبية بأسلوب مراحل Sonic الكلاسيكية: انطلاق، تل، منحنى، حلقة، فجوة، قفزة، نهاية."""
    P = lambda i, **k: Piece(id=i, **k)
    pieces = [
        P("start", name="انطلاق", kind="straight", length_m=40, width_m=10),
        P("rise", name="تل صاعد", kind="slope", length_m=26, pitch_deg=18, width_m=10),
        P("crest", name="قمة التل", kind="slope", length_m=26, pitch_deg=-18, width_m=10),
        P("flat1", kind="straight", length_m=24, width_m=10),
        P("bend1", name="منعطف يمين", kind="arc", radius_m=34, angle_deg=-110, width_m=10, bank_deg=14),
        P("run1", kind="straight", length_m=26, width_m=10),
        P("loop", name="حلقة", kind="loop", radius_m=14, width_m=9, style="loop"),
        P("run2", kind="straight", length_m=30, width_m=10),
        P("dip", name="هبوط", kind="slope", length_m=26, pitch_deg=-14, width_m=10),
        P("level", kind="slope", length_m=26, pitch_deg=14, width_m=10),
        P("bend2", name="منعطف يسار", kind="arc", radius_m=40, angle_deg=140, width_m=12, bank_deg=-16, pitch_deg=8),
        P("gap", name="فجوة", kind="gap", length_m=14),
        P("land", name="هبوط", kind="slope", length_m=30, pitch_deg=-8, width_m=10),
        P("goal", name="النهاية", kind="straight", length_m=24, width_m=14),
    ]
    markers = [Marker(id="m_start", kind="start", piece="start", t=0.1), Marker(id="m_cp1", kind="checkpoint", piece="flat1", t=0.5),
               Marker(id="m_spring", kind="spring", piece="run1", t=0.5), Marker(id="m_cp2", kind="checkpoint", piece="run2", t=0.7),
               Marker(id="m_goal", kind="goal", piece="goal", t=0.7)]
    s = Stage(name="GreenHillDemo", pieces=pieces, markers=markers)
    return apply_theme(s, "green_hill")


def autobridges(stage: Stage, passes: int = 12) -> Stage:
    """يرفع المقطع العلوي عند كل تقاطع ضيّق الارتفاع (نقطتا المقطع كاملاً، والجارتان بنصف الرفع لتخفيف الميل)."""
    from . import geometry
    st = stage.model_copy(deep=True)
    n = len(st.points)
    if st.mode != "spline" or n < 3:
        return st
    for _ in range(passes):
        bad = [c for c in geometry.crossings(geometry.centerline(st), st) if c["bad"]]
        if not bad:
            break
        c = max(bad, key=lambda q: q["need"] - q["dy"])
        k = c["upper_piece"]
        target = c["lower_y"] + c["need"] + 0.5
        raise_by = max(0.0, target - min(st.points[k].y, st.points[(k + 1) % n].y))
        for j in (k, (k + 1) % n):
            st.points[j].y = max(st.points[j].y, target)
        for raw in (k - 1, k + 2):
            if st.closed or 0 <= raw < n:
                j = raw % n
                if st.points[j].y < target:
                    st.points[j].y += raise_by * 0.5
    return st


def sample_spline() -> Stage:
    """مسار مرسوم تجريبي بشكل متعرّج يمرّ فوق نفسه مرة (حلقة أفقية) مثل رسم الورقة."""
    xy = [(0, 0), (60, -8), (120, 10), (170, 60), (190, 130), (150, 190), (80, 200), (30, 160), (50, 110), (110, 100), (150, 125), (140, 170),
          (100, 190), (60, 150), (80, 90), (140, 50), (230, 30), (300, 70), (330, 140)]
    ys = [0, 0, 2, 6, 10, 10, 8, 6, 6, 9, 14, 18, 18, 12, 6, 3, 2, 2, 0]
    pts = [Point(id=f"pt{i + 1}", x=x, z=z, y=y, width_m=10 if i % 6 else 12, bank_deg=0) for i, ((x, z), y) in enumerate(zip(xy, ys))]
    pts[15].loop, pts[15].loop_radius_m = True, 13.0
    pts[15].style = "main"
    s = Stage(name="DrawnDemo", mode="spline", points=pts,
              markers=[Marker(id="m_start", kind="start", piece="pt1", t=0.2), Marker(id="m_goal", kind="goal", piece="pt18", t=0.7)])
    return apply_theme(s, "green_hill")


def pieces_to_points(stage: Stage) -> Stage:
    """يحوّل مسار القطع إلى نقاط رسم (لتعديله بالسحب). الأقواس/المنحدرات تُؤخذ بعيّنات كافية، والحلقة تصبح خاصية على نقطتها، والفجوة gap_after.
    العلامات تُمسح (لاختلاف تقسيم المقاطع)."""
    import math
    import numpy as np
    from . import geometry
    cl = geometry._centerline_pieces(stage)
    pts: list[Point] = []
    loop_idx: int | None = None
    for pi, p in enumerate(stage.pieces):
        rows = np.flatnonzero(cl["piece"] == pi)
        if len(rows) == 0:
            continue
        def mk(k: int, pid: str) -> Point:
            f, u, pos = cl["f"][k], cl["u"][k], cl["pos"][k]
            r0 = np.cross(f, [0.0, 1.0, 0.0]); r0 = r0 / max(1e-9, np.linalg.norm(r0)) if np.linalg.norm(r0) > 1e-6 else np.array([0.0, 0.0, 1.0])
            u0 = np.cross(r0, f)
            bank = math.degrees(math.atan2(-float(np.dot(u, r0)), float(np.dot(u, u0))))
            return Point(id=pid, x=float(pos[0]), y=float(pos[1]), z=float(pos[2]), width_m=float(max(1.0, cl["width"][k])), bank_deg=float(max(-60, min(60, bank))), style=p.style if p.style in stage.styles else next(iter(stage.styles)))
        after_loop = loop_idx is not None and p.kind != "loop"
        if after_loop:
            pts[loop_idx].style = p.style if p.style in stage.styles else pts[loop_idx].style     # نمط ما بعد الحلقة
        if p.kind == "loop":
            pt = mk(rows[0], p.id)
            pt.loop, pt.loop_radius_m, pt.loop_shift_m, pt.loop_style, pt.bank_deg = True, float(p.radius_m), float(p.shift_m), pt.style, 0.0
            pts.append(pt); loop_idx = len(pts) - 1
            continue
        L = float(cl["s"][rows[-1]] - cl["s"][rows[0]])
        sp = 8.0 if p.kind == "slope" else (min(30.0, max(3.0, p.radius_m * 0.35)) if p.kind == "arc" else 40.0)
        k = max(1, int(math.ceil(L / sp))) if p.kind != "straight" else 1
        if p.kind == "gap":
            k = 1
        picks = [rows[int(round(j * (len(rows) - 1) / k))] for j in range(k)]
        if after_loop:                                   # أول عيّنة هي مخرج الحلقة نفسه (يولّده المحرّك)
            picks = picks[1:]
            loop_idx = None
        for j, kk in enumerate(picks):
            pt = mk(kk, p.id if j == 0 else f"{p.id}_{j}")
            if p.kind == "gap" and j == 0:
                pt.gap_after = True
            pts.append(pt)
    last_piece = stage.pieces[-1]
    if last_piece.kind != "loop":
        k = len(cl["pos"]) - 1
        f, u, pos = cl["f"][k], cl["u"][k], cl["pos"][k]
        pts.append(Point(id="end", x=float(pos[0]), y=float(pos[1]), z=float(pos[2]), width_m=float(max(1.0, cl["width"][k])), style=last_piece.style if last_piece.style in stage.styles else next(iter(stage.styles))))
    d = stage.model_dump()
    d.update(mode="spline", points=[q.model_dump() for q in pts], markers=[], closed=False)
    return Stage(**d)
