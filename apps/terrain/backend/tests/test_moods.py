import json, zipfile
import pytest
from app import moods, godotenv, levels as L
from app.schemas import Project, Level, Mood


def _mood(**kw):
    return Mood(enabled=True, **kw)


def test_presets_valid_and_resolve_for_every_hour():
    for k, v in moods.PRESETS.items():
        m = _mood(preset=k, **{a: b for a, b in v.items() if a != "label"})
        r = moods.resolve(m)
        assert r["ambient_energy"] >= moods.MIN_AMBIENT - 1e-9           # لا سواد تام
    for h in range(0, 25):
        r = moods.resolve(_mood(time_h=float(h)))
        assert 0 <= r["light_energy"] <= 1.3 and r["light_elevation"] >= 2.5


def test_time_of_day_moves_sun_and_dims_night():
    noon, night = moods.resolve(_mood(time_h=12)), moods.resolve(_mood(time_h=0))
    assert noon["elevation_deg"] > 60 and not noon["is_moon"] and night["is_moon"]
    assert noon["light_energy"] > 2.5 * night["light_energy"] > 0
    assert moods.sun_angles(6)[1] == pytest.approx(90) and moods.sun_angles(18)[1] == pytest.approx(270)
    assert moods.resolve(_mood(time_h=0))["stars"] > 0.5 and moods.resolve(_mood(time_h=12))["stars"] == 0


def test_tint_pulls_colors_but_keeps_brightness():
    plain = moods.resolve(_mood(time_h=13)); red = moods.resolve(_mood(time_h=13, tint="#ff0000", tint_strength=1.0))
    assert plain["horizon"] != red["horizon"]
    r, g, b = moods._hex(red["horizon"]); assert r > g and r > b
    assert abs(moods._lum(moods._hex(red["horizon"])) - moods._lum(moods._hex(plain["horizon"]))) < 0.2
    dark = moods.resolve(_mood(time_h=0, tint="#00ff00", tint_strength=1.0)); assert max(moods._hex(dark["zenith"])) < 0.2     # الليل يبقى ليلاً


def test_clouds_follow_wind():
    p = Project(); p.wind.direction_deg = 90; p.wind.strength = 0.9
    r = moods.resolve(p.mood, p.wind)
    assert r["wind_dir"][0] == pytest.approx(1.0) and r["wind_strength"] == 0.9


def test_shaders_wellformed_and_parse_params():
    s = moods.sky_shader()
    assert s.startswith("// TerrainForge sky") and "shader_type sky;" in s and "AT_CUBEMAP_PASS" in s and "EYEDIR" in s
    assert s.count("{") == s.count("}") and s.count("(") == s.count(")")
    for u in moods.SKY_PARAMS:
        assert f" {u}" in s and u in moods._UNI_THREE.replace("\n", " ") or u in ("sun_dir", "wind_dir", "wind_strength"), u
    assert set(moods.shader_params(moods.resolve(Mood()))) == set(moods.SKY_PARAMS)


def test_scene_uses_mood_sky_and_fog_and_volumetric_only_on_high():
    for q, vol in (("low", False), ("medium", False), ("high", True)):
        p = Project(); p.mood.enabled = True; p.lighting.quality = q
        lt = godotenv.lighting_for(p)
        parts = godotenv.scene_parts(lt, 2000)
        assert "tf_sky.gdshader" in parts["ext"] and "ShaderMaterial" in parts["sub"] and "PanoramaSky" not in parts["sub"]
        assert "fog_enabled = true" in parts["sub"] and ("volumetric_fog_enabled = true" in parts["sub"]) == vol


def test_disabled_mood_changes_nothing():
    p = Project(); lt = godotenv.lighting_for(p)
    assert "mood" not in lt and "tf_sky" not in godotenv.scene_parts(lt, 1000)["sub"]
    assert moods.files(p) == {}


def test_export_contains_sky_and_no_project_godot(tmp_path):
    p = Project(); p.world.size_x_m = p.world.size_y_m = 500; p.mood.enabled = True; p.mood.preset = "dark"; p.mood.time_h = 23.5
    p.levels = [Level(id="a", x_m=0, y_m=0, w_m=500, h_m=500)]
    out = tmp_path / "m.zip"; L.export_levels(p, str(out), 65, 256)
    z = zipfile.ZipFile(out); n = set(z.namelist())
    assert {"World_Game/sky/tf_sky.gdshader", "World_Game/sky/mood.json"} <= n and not any(x.endswith("project.godot") for x in n)
    tscn = z.read("World_Game/Level1/Level1.tscn").decode()
    assert "res://World_Game/sky/tf_sky.gdshader" in tscn
    assert json.loads(z.read("World_Game/sky/mood.json"))["resolved"]["is_moon"] is True


def test_api_endpoints():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    assert "storm" in c.get("/api/mood/presets").json()["presets"]
    g = c.get("/api/mood/sky-glsl").json(); assert "tf_sky" in g["fn"] and "uniform" in g["uniforms"]
    r = c.post("/api/mood/resolve", json={"mood": {"time_h": 3, "enabled": True}, "wind": {}}).json(); assert r["is_moon"] is True
    assert c.post("/api/mood/resolve", json={"mood": {"time_h": 99}}).status_code == 422
