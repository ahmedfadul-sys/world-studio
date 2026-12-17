import json, zipfile
import pytest
from gdtoolkit.parser import parser
from app import weather as W, moods, levels as L
from app.schemas import Project, Level, Weather


def _proj(kind="rain", **kw):
    p = Project(); p.weather.enabled = True; p.weather.kind = kind
    for k, v in kw.items():
        setattr(p.weather, k, v)
    p.world.size_x_m = p.world.size_y_m = 500
    p.levels = [Level(id="a", x_m=0, y_m=0, w_m=500, h_m=500)]
    return p


def test_presets_valid_and_moods_exist():
    for k, v in W.PRESETS.items():
        Weather(**{a: b for a, b in v.items() if a not in ("label", "mood")})
        assert v["mood"] in moods.PRESETS, k


def test_amount_scales_with_intensity_and_quality():
    assert W.amount("rain", 1.0, "high") > W.amount("rain", 0.3, "high") > 0
    assert W.amount("rain", 0.6, "low") < W.amount("rain", 0.6, "medium") < W.amount("rain", 0.6, "high")
    assert max(W.amount(k, 1.0, "high") for k in W.BASE_AMOUNT) <= 1500                # سقف صغير لأجهزة 4 جيجا


@pytest.mark.parametrize("kind", ["rain", "snow", "sand"])
def test_setup_script_parses_and_follows_wind(kind):
    p = _proj(kind, snow_cover=0.6 if kind == "snow" else 0.0); p.wind.direction_deg = 90; p.wind.strength = 0.8
    gd = W.setup_gd(p)
    parser.parse(gd)
    assert f'const KIND := "{kind}"' in gd and "const WIND_DIR := Vector2(1.00000" in gd and "const WIND_STRENGTH := 0.800" in gd


def test_snow_shader_wellformed():
    s = W.SNOW_SHADER
    assert "shader_type spatial;" in s and s.count("{") == s.count("}") and "MODEL_NORMAL_MATRIX" in s


def test_disabled_exports_nothing():
    assert W.files(Project()) == {}


@pytest.mark.parametrize("kind,snow", [("rain", False), ("snow", True), ("sand", False)])
def test_export_wires_weather_without_project_godot(tmp_path, kind, snow):
    p = _proj(kind, snow_cover=0.5 if snow else 0.0)
    out = tmp_path / "w.zip"; L.export_levels(p, str(out), 65, 256)
    z = zipfile.ZipFile(out); n = set(z.namelist())
    assert {"World_Game/weather/weather.json", "World_Game/tools/weather_setup.gd"} <= n and not any(x.endswith("project.godot") for x in n)
    assert ("World_Game/weather/snow_cover.gdshader" in n) == snow
    assert "weather_setup.gd" in z.read("World_Game/Level1/level.gd").decode()
    assert json.loads(z.read("World_Game/weather/weather.json"))["kind"] == kind


def test_api_presets():
    from fastapi.testclient import TestClient
    from app.main import app
    assert "sandstorm" in TestClient(app).get("/api/weather/presets").json()["presets"]
