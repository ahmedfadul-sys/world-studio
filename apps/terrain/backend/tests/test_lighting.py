import io, json, math, zipfile
import cv2, numpy as np, pytest
from app import godotenv, hdri, texlib
from app.schemas import Project, Lighting


def fake_hdr(sun_u=0.25, sun_v=0.2, w=1024, sun=True):
    """equirect: سماء زرقاء خافتة + (اختيارياً) قرص شمس ساطع عند (u,v)."""
    h = w // 2
    img = np.full((h, w, 3), 0.4, np.float32)
    if sun:
        cx, cy = int(sun_u * w), int(sun_v * h)
        cv2.circle(img, (cx, cy), 6, (900.0, 900.0, 800.0), -1)
    ok, buf = cv2.imencode(".hdr", img)
    assert ok
    return buf.tobytes()


class FakeClient:
    def __init__(self, data):
        self.data = data
    def __enter__(self): return self
    def __exit__(self, *a): return False


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("TERRAIN_DATA_DIR", str(tmp_path))
    return tmp_path


def patch_net(monkeypatch, data, lic="CC0"):
    import hashlib
    md5 = hashlib.md5(data).hexdigest()
    def _get(c, url, binary=False, limit=0):
        if url.endswith("/info/sky1"): return {"name": "Sky One", "license": lic, "authors": {"Greg": "All"}}
        if url.endswith("/files/sky1"): return {"hdri": {"1k": {"hdr": {"url": "https://dl.polyhaven.org/sky1_1k.hdr", "md5": md5}}}}
        if binary: return data
        raise AssertionError(url)
    monkeypatch.setattr(hdri, "_get", _get)
    monkeypatch.setattr(hdri, "make_client", lambda: FakeClient(None))


def test_analyze_finds_sun_direction():
    d = fake_hdr(0.25, 0.2)
    img = cv2.imdecode(np.frombuffer(d, np.uint8), cv2.IMREAD_UNCHANGED)
    r = hdri.analyze(img)
    assert abs(r["sun_azimuth"] - 90) < 3          # u=0.25 → شرق
    assert abs(r["sun_elevation"] - (90 - 0.2 * 180)) < 3
    assert r["has_sun"]


def test_analyze_overcast_has_no_sun():
    img = cv2.imdecode(np.frombuffer(fake_hdr(sun=False), np.uint8), cv2.IMREAD_UNCHANGED)
    assert not hdri.analyze(img)["has_sun"]


def test_fetch_caches_and_rejects_non_cc0(env, monkeypatch):
    patch_net(monkeypatch, fake_hdr())
    r = hdri.fetch("sky1", "1k")
    assert r["cached"] is False and r["has_sun"] and (hdri.pack_dir("sky1", "1k") / "sky1_1k.hdr").is_file()
    assert hdri.fetch("sky1", "1k")["cached"] is True
    patch_net(monkeypatch, fake_hdr(), lic="CC-BY")
    with pytest.raises(texlib.TexError):
        hdri.fetch("sky1", "2k")


def test_bad_ids_and_res():
    with pytest.raises(texlib.TexError): hdri.fetch("../x", "1k")
    with pytest.raises(texlib.TexError): hdri.fetch("sky1", "8k")


def test_sun_rows_light_direction():
    # الضوء يسطع على -Z المحلي؛ يجب أن يتجه بعيداً عن الشمس: (0,0,-1) محوّلاً = -اتجاه_الشمس
    for az, el in [(0, 30), (90, 45), (200, 10), (300, 60), (45, 89.9)]:
        r = godotenv.sun_rows(az, el)
        v = (r[2] * -1, r[5] * -1, r[8] * -1)               # الصف i عمود Z في الموضع 2,5,8 → M·(0,0,-1)
        s = (math.sin(math.radians(az)) * math.cos(math.radians(el)), math.sin(math.radians(el)), -math.cos(math.radians(az)) * math.cos(math.radians(el)))
        assert all(abs(v[i] + s[i]) < 1e-6 for i in range(3))
        # الأساس متعامد
        X = (r[0], r[3], r[6]); Y = (r[1], r[4], r[7])
        assert abs(sum(a * b for a, b in zip(X, Y))) < 1e-6


def test_scene_parts_with_and_without_sky(env, monkeypatch):
    p = Project()
    lt = godotenv.lighting_for(p, hdri)
    parts = godotenv.scene_parts(lt, 4000)
    assert "ProceduralSkyMaterial" in parts["sub"] and "tonemap_mode = 4" in parts["sub"]
    patch_net(monkeypatch, fake_hdr(0.25, 0.2)); hdri.fetch("sky1", "1k")
    p.lighting = Lighting(hdri="sky1", quality="high", hdri_rotation_deg=90)
    lt = godotenv.lighting_for(p, hdri)
    assert abs(lt["az"] - 0.0) < 3                           # شرق (90°) مع دوران +90° → شمال
    parts = godotenv.scene_parts(lt, 4000)
    assert "PanoramaSkyMaterial" in parts["sub"] and "sky_rotation" in parts["sub"] and "ssao_enabled" in parts["sub"] and "shadow_enabled = true" in parts["sun"]
    low = godotenv.scene_parts(godotenv.lighting_for(Project(lighting=Lighting(quality="low")), hdri), 4000)
    assert "fog_enabled" not in low["sub"] and "ssao" not in low["sub"]


def test_profiles_have_hints_and_no_project_file():
    for q in ("low", "medium", "high"):
        assert godotenv.quality_profile(q)["hint"]
    assert not hasattr(godotenv, "project_godot")


def test_levels_zip_merges_into_existing_game(env, monkeypatch, tmp_path):
    from app import levels as L
    from app.schemas import Level
    patch_net(monkeypatch, fake_hdr(0.25, 0.2)); hdri.fetch("sky1", "1k")
    p = Project(); p.world.size_x_m = 2000; p.world.size_y_m = 2000
    p.levels = [Level(id="a", x_m=0, y_m=0, w_m=1000, h_m=1000)]
    p.lighting = Lighting(hdri="sky1", quality="medium")
    out = tmp_path / "w.zip"
    r = L.export_levels(p, str(out), 65, 256)
    z = zipfile.ZipFile(out); names = set(z.namelist())
    assert "project.godot" not in names and "CREDITS.txt" not in names
    assert {"World_Game/CREDITS.txt", "World_Game/tools/fly_camera.gd", "World_Game/tools/FlyCam.tscn", "World_Game/sky/sky1_1k.hdr"} <= names
    t = z.read("World_Game/Level1/Level1.tscn").decode()
    assert "PanoramaSkyMaterial" in t and 'res://World_Game/sky/sky1_1k.hdr' in t and "tonemap_mode = 4" in t and 'name="FlyCam"' not in t and "Camera3D" not in t and 'name="Sun"' in t
    assert "FlyCam" in z.read("World_Game/tools/FlyCam.tscn").decode() and "World_Game/tools/fly_camera.gd" in z.read("World_Game/tools/FlyCam.tscn").decode()
    assert r["quality"] == "medium" and r["sky"] == "sky1" and r["note"] is None


def test_missing_sky_falls_back_with_note(env, tmp_path):
    from app import levels as L
    from app.schemas import Level
    p = Project(); p.world.size_x_m = 2000; p.world.size_y_m = 2000
    p.levels = [Level(id="a", x_m=0, y_m=0, w_m=1000, h_m=1000)]
    p.lighting = Lighting(hdri="not_downloaded")
    out = tmp_path / "w.zip"
    r = L.export_levels(p, str(out), 65, 256)
    assert r["note"] and "ProceduralSkyMaterial" in zipfile.ZipFile(out).read("World_Game/Level1/Level1.tscn").decode()
