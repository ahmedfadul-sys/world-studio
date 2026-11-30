import json, math, zipfile
from app import wind
from app.schemas import Project, Level


def test_direction_compass():
    assert wind.direction(0) == (0.0, 1.0)
    e, n = wind.direction(90); assert abs(e - 1) < 1e-9 and abs(n) < 1e-9


def test_files_reflect_settings_and_godot_axes():
    p = Project(); p.wind.direction_deg = 90; p.wind.strength = 0.8; p.wind.leaves_amount = 77; p.wind.dust = False
    f = wind.files(p)
    j = json.loads(f["wind/wind.json"])
    assert j["godot_dir_xz"] == [1.0, -0.0] or j["godot_dir_xz"] == [1.0, 0.0]
    assert "wind_strength : hint_range(0.0, 1.0) = 0.800" in f["wind/wind_sway.gdshader"]
    assert "vec2(1.00000, -0.00000)" in f["wind/wind_sway.gdshader"] or "vec2(1.00000, 0.00000)" in f["wind/wind_sway.gdshader"]
    assert "leaves_amount := 77" in f["wind/wind_particles.gd"] and "dust_amount := 0" in f["wind/wind_particles.gd"]
    p.wind.enabled = False
    assert "= 0.000;" in wind.shader(p)


def test_export_contains_wind(tmp_path):
    from app import levels as L
    p = Project(); p.world.size_x_m = p.world.size_y_m = 500
    p.levels = [Level(id="a", x_m=0, y_m=0, w_m=500, h_m=500)]
    out = tmp_path / "w.zip"; L.export_levels(p, str(out), 65, 256)
    n = zipfile.ZipFile(out).namelist()
    assert {"World_Game/wind/wind.json", "World_Game/wind/wind_sway.gdshader", "World_Game/wind/wind_particles.gd"} <= set(n)
