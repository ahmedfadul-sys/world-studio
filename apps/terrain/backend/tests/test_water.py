import json, zipfile
import pytest
from app import waterfx as water
from app.schemas import Project, Level, Water


def test_shaders_are_wellformed_and_in_sync_with_preview_constants():
    full, lite = water.shader(True), water.shader(False)
    assert "hint_depth_texture" in full and "hint_screen_texture" in full and "INV_PROJECTION_MATRIX" in full
    assert "hint_depth_texture" not in lite and "hint_screen_texture" not in lite      # الخفيف بلا قراءة شاشة/عمق (يوفّر تمريرة)
    for s in (full, lite):
        assert s.count("{") == s.count("}") and s.count("(") == s.count(")")
        assert "const vec3 WAVES[4]" in s and "NORMAL = normalize((VIEW_MATRIX" in s
    for a, f, amp in water.WAVES:                                  # نفس القيم يجب أن تكون في frontend/src/water.ts
        assert f"vec3({a:.3f}, {f:.3f}, {amp:.3f})" in full
    ts = open(__file__.replace("backend/tests/test_water.py", "frontend/src/water.ts")).read()
    for a, f, amp in water.WAVES:
        assert f"[{a}, {f}, {amp}]" in ts or f"[{a:.1f}, {f}, {amp}]" in ts, (a, f, amp)


def test_settings_follow_wind_and_quality():
    p = Project(); p.wind.direction_deg = 90; p.wind.strength = 0.9; p.lighting.quality = "low"; p.water.absorption_depth_m = 3.5
    s = water.settings(p)
    assert s["lite"] is True and s["params"]["wind_dir"] == [1.0, -0.0] or s["params"]["wind_dir"] == [1.0, 0.0]
    assert s["params"]["wind_strength"] == 0.9 and s["params"]["absorption_depth_m"] == 3.5 and s["params"]["shallow_color"].startswith("#")


def test_presets_valid_and_export_contains_water(tmp_path):
    from app import levels as L
    for k, v in water.PRESETS.items():
        Water(**{a: b for a, b in v.items() if a != "label"})
    p = Project(); p.world.size_x_m = p.world.size_y_m = 500
    p.levels = [Level(id="a", x_m=0, y_m=0, w_m=500, h_m=500)]
    out = tmp_path / "w.zip"; L.export_levels(p, str(out), 65, 256)
    z = zipfile.ZipFile(out); n = set(z.namelist())
    assert {"World_Game/water/water.json", "World_Game/water/tf_water.gdshader", "World_Game/water/tf_water_lite.gdshader", "World_Game/tools/water_setup.gd"} <= n
    assert "water_setup.gd" in z.read("World_Game/Level1/level.gd").decode()
    assert json.loads(z.read("World_Game/water/water.json"))["format"] == "terrainforge-water"


def test_godot_scripts_parse_with_water():
    pytest.importorskip("gdtoolkit")
    from gdtoolkit.parser import parser
    from app import levels
    parser.parse(water.SETUP_GD); parser.parse(levels._GD)
