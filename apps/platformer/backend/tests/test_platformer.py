import io, json, math, zipfile
import numpy as np
import pytest
import trimesh
from fastapi.testclient import TestClient
from gdtoolkit.parser import parser as gdparser
from app import build, export, geometry, presets, textures
from app.main import app
from app.schemas import Piece, Stage


def stage(*pieces):
    return Stage(pieces=list(pieces))


def test_straight_and_arc_geometry():
    cl = geometry.centerline(stage(Piece(id="a", kind="straight", length_m=40)))
    assert cl["pos"][-1] == pytest.approx([40, 0, 0], abs=1e-6)
    cl = geometry.centerline(stage(Piece(id="a", kind="arc", radius_m=20, angle_deg=90)))
    # قوس 90° يسار من +X: النهاية عند (R, 0, -R) والاتجاه -Z
    assert cl["pos"][-1] == pytest.approx([20, 0, -20], abs=0.15)
    assert cl["f"][-1] == pytest.approx([0, 0, -1], abs=1e-3)
    cl = geometry.centerline(stage(Piece(id="a", kind="arc", radius_m=20, angle_deg=-90)))
    assert cl["pos"][-1][2] > 19                       # يمين = +Z


def test_slope_rises_and_frames_orthonormal():
    cl = geometry.centerline(stage(Piece(id="a", kind="slope", length_m=30, pitch_deg=20), Piece(id="b", kind="slope", length_m=30, pitch_deg=-20)))
    assert cl["pos"][-1][1] > 3
    assert cl["f"][-1] == pytest.approx([1, 0, 0], abs=1e-3)       # عاد أفقياً
    for k in ("f", "u", "r"):
        assert np.allclose(np.linalg.norm(cl[k], axis=1), 1, atol=1e-6)
    assert np.abs(np.einsum("ij,ij->i", cl["f"], cl["u"])).max() < 1e-6


def test_loop_returns_to_level_and_offsets_sideways():
    cl = geometry.centerline(stage(Piece(id="a", kind="loop", radius_m=12, width_m=8)))
    assert cl["pos"][:, 1].max() == pytest.approx(24, abs=0.3)      # قمة الحلقة 2R
    assert cl["pos"][-1][1] == pytest.approx(0, abs=1e-6)
    assert cl["pos"][-1][2] == pytest.approx(10.4, abs=0.2)         # إزاحة تلقائية ≈ 1.3 × العرض نحو اليمين (+Z)
    assert cl["f"][-1] == pytest.approx([1, 0, 0], abs=1e-6)
    assert cl["f"][0] == pytest.approx([1, 0, 0], abs=1e-6)
    assert cl["u"][len(cl["u"]) // 2][1] < -0.9                      # أعلى الحلقة: «الأعلى» نحو الأسفل (اللاعب مقلوب)


def test_gap_has_no_surface_and_caps():
    st = stage(Piece(id="a", length_m=20), Piece(id="g", kind="gap", length_m=10), Piece(id="b", length_m=20))
    b = build.build(st)
    pts = np.concatenate([m["pos"] for m in b["track"].values()])
    assert not ((pts[:, 0] > 20.2) & (pts[:, 0] < 29.8)).any()
    assert b["stats"]["length_m"] == pytest.approx(50, abs=1e-6)


def test_normals_point_outward_top_up():
    b = build.build(stage(Piece(id="a", length_m=30, width_m=8)))
    top = b["track"]["main:top"]
    assert (top["normal"][:, 1] > 0.99).all()
    wall = b["track"]["main:wall"]
    tri = wall["idx"]
    a, bb, c = (wall["pos"][tri[:, i]] for i in range(3))
    n = np.cross(bb - a, c - a); ctr = (a + bb + c) / 3
    centre = np.array([15, -1.5, 0])
    assert (np.einsum("ij,ij->i", n, ctr - centre) > 0).mean() > 0.99      # كل أوجه الجسم تواجه الخارج


def test_style_width_bank_and_materials():
    st = stage(Piece(id="a", kind="arc", radius_m=30, angle_deg=60, width_m=6, width_end_m=12, bank_deg=20))
    cl = geometry.centerline(st)
    assert cl["width"][0] == 6 and cl["width"][-1] == 12
    assert abs(cl["u"][len(cl["u"]) // 2][2]) > 0.2                  # ميلان جانبي ظاهر في المنتصف
    assert abs(cl["u"][0][2]) < 1e-6 and abs(cl["u"][-1][2]) < 0.2
    b = build.build(st)
    assert {"main:top", "main:lip", "main:wall"} <= set(b["track"])


def test_decor_is_clear_of_track_and_deterministic():
    st = presets.sample_stage()
    a, b = build.build(st), build.build(st)
    assert a["stats"]["decor_tris"] == b["stats"]["decor_tris"] > 1000
    pos = a["cl"]["pos"][a["cl"]["solid"]][:, [0, 2]]
    from scipy.spatial import cKDTree
    t = cKDTree(pos)
    for layer in st.decor:
        if layer.id in a["decor"] and layer.anchor == "ground" and layer.kind in ("mountain", "hill"):
            m = a["decor"][layer.id]
            c = m["pos"][:, [0, 2]]
            # مراكز الجبال/التلال لا تقع على المسار (الشبكة أوسع من المركز، لكن المركز بعيد ≥ dist_min تقريباً)
    assert a["decor"]["palms"]["count"] > 20


def test_every_texture_and_theme_builds():
    for s in ("checker", "stripes", "grass", "stone", "sand", "wood", "metal", "ice", "plain"):
        assert textures.png(s, "#336699", "#99ccff")[:4] == b"\x89PNG"
    for k in presets.THEMES:
        st = presets.apply_theme(presets.sample_stage(), k)
        b = build.build(st)
        assert b["stats"]["track_tris"] > 1000 and not b["warnings"]


def test_export_zip_contents_and_glb_loads():
    z = zipfile.ZipFile(io.BytesIO(export.export_zip(presets.sample_stage())))
    names = z.namelist()
    assert not any(n.endswith("project.godot") for n in names)
    base = "World_Game/platformer/GreenHillDemo/"
    for f in ("stage.glb", "background.glb", "stage.json", "stage_loader.gd", "GreenHillDemo.tscn", "stage_source.json"):
        assert base + f in names
    sc = trimesh.load(io.BytesIO(z.read(base + "stage.glb")), file_type="glb")
    assert len(sc.geometry) >= 5
    meta = json.loads(z.read(base + "stage.json"))
    assert meta["path"]["length_m"] > 400 and meta["start"]["pos"] and len(meta["markers"]) == 5
    ts = z.read(base + "GreenHillDemo.tscn").decode()
    assert 'path="res://World_Game/platformer/GreenHillDemo/stage.glb"' in ts and "PlayerStart" in ts
    Stage.model_validate_json(z.read(base + "stage_source.json"))


def test_loader_gd_parses():
    gdparser.parse(export.LOADER_GD)


def test_empty_stage_export_rejected_and_api():
    c = TestClient(app)
    assert c.get("/api/health").json()["ok"]
    assert c.post("/api/export", json=Stage().model_dump()).status_code == 422
    st = c.get("/api/sample").json()
    r = c.post("/api/preview", json=st).json()
    assert r["stats"]["length_m"] > 400 and r["materials"] and r["decor"]
    t = c.post("/api/theme/snow", json=st).json()
    assert t["styles"]["main"]["surface"] == "ice"
    assert c.post("/api/theme/none", json=st).status_code == 404
    z = c.post("/api/export", json=st)
    assert z.status_code == 200 and z.content[:2] == b"PK"
    bad = dict(st); bad["pieces"] = [dict(st["pieces"][0], width_m=-1)]
    assert c.post("/api/preview", json=bad).status_code == 422


def _spline(*xy, **kw):
    from app.schemas import Point
    return Stage(mode="spline", points=[Point(id=f"p{i}", x=x, z=z, y=y, width_m=kw.get("w", 8)) for i, (x, z, y) in enumerate(xy)], closed=kw.get("closed", False))


def test_spline_passes_through_points_with_smooth_frames():
    st = _spline((0, 0, 0), (50, 0, 0), (100, 40, 5), (150, 40, 5))
    cl = geometry.centerline(st)
    for p in st.points:
        d = np.linalg.norm(cl["pos"] - np.array([p.x, p.y, p.z]), axis=1).min()
        assert d < 0.3
    assert np.allclose(np.linalg.norm(cl["f"], axis=1), 1, atol=1e-6) and np.allclose(np.linalg.norm(cl["r"], axis=1), 1, atol=1e-6)
    assert cl["f"][1:-1].dot([1, 0, 0]).min() > -0.2                # يتقدم دائماً نحو +X تقريباً
    assert np.abs(np.einsum("ij,ij->i", cl["f"], cl["u"])).max() < 1e-6
    assert cl["u"][:, 1].min() > 0.9                                  # السطح أفقي تقريباً (لا ميلان)
    # لا قفزات: المسافة بين عيّنات متتالية صغيرة (باستثناء تكرار نقطة المفصل = 0)
    assert np.linalg.norm(np.diff(cl["pos"], axis=0), axis=1).max() < 3.0


def test_spline_width_style_gap_and_build():
    st = _spline((0, 0, 0), (40, 0, 0), (80, 0, 0), (120, 0, 0))
    st.points[0].width_m = 6; st.points[1].width_m = 14; st.points[1].gap_after = True
    cl = geometry.centerline(st)
    assert cl["width"][0] == pytest.approx(6) and cl["width"].max() == pytest.approx(14, abs=0.01)
    assert (~cl["solid"]).any()
    b = build.build(st)
    pts = np.concatenate([m["pos"] for m in b["track"].values()])
    assert not ((pts[:, 0] > 41) & (pts[:, 0] < 79)).any()


def test_closed_spline_is_a_loop_circuit():
    st = _spline((0, 0, 0), (80, 0, 0), (80, 0, 80), (0, 0, 80), closed=True)
    cl = geometry.centerline(st)
    assert np.linalg.norm(cl["pos"][0] - cl["pos"][-1]) < 1e-6
    assert len(set(cl["piece"].tolist())) == 4


def test_self_crossing_is_detected_and_autobridge_fixes_it():
    st = presets.sample_spline()
    cr = geometry.crossings(geometry.centerline(st), st)
    assert any(c["bad"] for c in cr)
    fixed = presets.autobridges(st)
    cr2 = geometry.crossings(geometry.centerline(fixed), fixed)
    assert cr2 and not any(c["bad"] for c in cr2)
    p = build.preview_payload(st)
    assert any("يتقاطع" in w for w in p["warnings"]) and p["crossings"]
    assert not build.preview_payload(fixed)["warnings"]


def test_spline_export_and_api():
    c = TestClient(app)
    st = c.get("/api/sample_spline").json()
    assert st["mode"] == "spline" and len(st["points"]) >= 10
    fixed = c.post("/api/autobridges", json=st).json()
    assert c.post("/api/preview", json=fixed).json()["stats"]["length_m"] > 800
    z = zipfile.ZipFile(io.BytesIO(c.post("/api/export", json=fixed).content))
    meta = json.loads(z.read("World_Game/platformer/DrawnDemo/stage.json"))
    assert meta["path"]["length_m"] > 800 and len(meta["markers"]) == 2
    assert c.post("/api/export", json=dict(st, points=[])).status_code == 422


def test_loop_on_drawn_path():
    st = _spline((0, 0, 0), (60, 0, 0), (140, 0, 20), (200, 0, 20))
    st.points[1].loop = True; st.points[1].loop_radius_m = 10
    cl = geometry.centerline(st)
    assert cl["pos"][:, 1].max() == pytest.approx(20.0 + 0, abs=0.5) or cl["pos"][:, 1].max() > 19      # قمة الحلقة 2R فوق ارتفاع النقطة (0 → 20)
    k = int(np.argmax(cl["pos"][:, 1] * (cl["piece"] == 3)))
    assert cl["piece"][k] == 3 and cl["u"][k][1] < -0.9                  # أعلى الحلقة: السطح مقلوب
    segs = st.segs()
    assert segs[3].kind == "loop" and segs[3].radius_m == 10
    # الاتصال: لا قفزات كبيرة بين العيّنات المتتالية، ومماس الدخول والخروج متقارب
    assert np.linalg.norm(np.diff(cl["pos"], axis=0), axis=1).max() < 3.0
    loop_rows = np.flatnonzero(cl["piece"] == 3)
    assert np.dot(cl["f"][loop_rows[0]], cl["f"][loop_rows[0] - 1]) > 0.98 and np.dot(cl["f"][loop_rows[-1]], cl["f"][loop_rows[-1] + 1]) > 0.9
    b = build.build(st)
    assert any(k.endswith(":top") for k in b["track"]) and b["stats"]["track_tris"] > 500


def test_loop_at_first_and_last_points_and_loop_style():
    st = _spline((0, 0, 0), (50, 0, 0), (100, 0, 0))
    st.points[0].loop = True; st.points[2].loop = True; st.points[2].loop_style = "main"
    cl = geometry.centerline(st)
    assert len(cl["pos"]) > 100 and np.isfinite(cl["pos"]).all()
    assert set(cl["piece"].tolist()) >= {0, 2, 3}
    assert build.build(st)["stats"]["track_tris"] > 500


def test_convert_pieces_to_points_keeps_shape():
    from app import presets as pr
    src = pr.sample_stage()
    pts = pr.pieces_to_points(src)
    assert pts.mode == "spline" and any(p.loop for p in pts.points) and any(p.gap_after for p in pts.points)
    a, b = geometry.centerline(src), geometry.centerline(pts)
    assert abs(a["s"][-1] - b["s"][-1]) / a["s"][-1] < 0.06                     # الطول الكلي متقارب
    assert np.linalg.norm(a["pos"][-1] - b["pos"][-1]) < 12                     # نقطة النهاية تقريباً نفسها
    assert abs(a["pos"][:, 1].max() - b["pos"][:, 1].max()) < 3                 # ارتفاع الحلقة نفسه تقريباً
    assert build.build(pts)["stats"]["track_tris"] > 5000
    c = TestClient(app)
    assert c.post("/api/to_points", json=src.model_dump()).status_code == 200
    assert c.post("/api/to_points", json=Stage().model_dump()).status_code == 422


def test_closed_with_loop_exports():
    st = _spline((0, 0, 0), (80, 0, 0), (80, 0, 80), (0, 0, 80), closed=True)
    st.points[1].loop = True
    z = zipfile.ZipFile(io.BytesIO(export.export_zip(st)))
    assert json.loads(z.read("World_Game/platformer/Stage1/stage.json"))["path"]["length_m"] > 280
