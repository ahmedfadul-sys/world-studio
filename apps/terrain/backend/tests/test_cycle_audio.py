import io, re, wave, zipfile
import numpy as np
import pytest
from gdtoolkit.parser import parser
from app import audio, moods, levels as L
from app.schemas import Project, Level


def _proj(**mood):
    p = Project(); p.mood.enabled = True
    for k, v in mood.items():
        setattr(p.mood, k, v)
    p.world.size_x_m = p.world.size_y_m = 500
    p.levels = [Level(id="a", x_m=0, y_m=0, w_m=500, h_m=500)]
    return p


def test_cycle_table_matches_resolve_and_covers_day():
    p = _proj(cycle_minutes=10, time_h=6)
    t = moods.cycle_table(p)
    assert t["n"] == 96 and all(len(v) == 96 for k, v in t.items() if k != "n")
    r = moods.resolve(p.mood.model_copy(update={"time_h": 12.0}), p.wind)
    assert t["zenith"][48] == r["zenith"] and t["day_factor"][48] == r["day_factor"]
    assert max(t["day_factor"]) > 0.9 > 0.1 > min(t["day_factor"])
    assert max(t["light_energy"]) > 2 * min(e for e in t["light_energy"] if e > 0)


def test_day_cycle_script_parses_and_only_exported_when_cycling():
    p = _proj(cycle_minutes=0); assert "tools/day_cycle.gd" not in moods.files(p)
    p = _proj(cycle_minutes=12, time_h=6)
    gd = moods.day_cycle_gd(p); parser.parse(gd)
    assert "const CYCLE_S := 720.0" in gd and "const N := 96" in gd and "tools/day_cycle.gd" in moods.files(p)


@pytest.mark.parametrize("name", audio.NAMES)
def test_wavs_valid_audible_not_clipped(name):
    b = audio.wav_bytes(name)
    with wave.open(io.BytesIO(b)) as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2 and w.getframerate() == audio.SR
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768.0
    assert len(x) / audio.SR >= 5 and 0.02 < np.sqrt((x ** 2).mean()) < 0.5 and np.abs(x).max() <= 0.99


def test_loops_seamless_enough():
    for n in ("wind", "rain", "crickets", "birds"):
        x = audio.render(n); step = np.abs(np.diff(x)).mean()
        assert abs(x[0] - x[-1]) < 12 * step + 0.05, n


def test_mix_rules_and_gd_constants_in_sync():
    day, night = audio.mix_levels(0.5, 0, 0, 1.0), audio.mix_levels(0.5, 0, 0, 0.0)
    assert day["birds"] > 0.9 and day["crickets"] == 0 and night["crickets"] > 0.9 and night["birds"] == 0
    wet = audio.mix_levels(0.5, 0.8, 0.5, 1.0); assert wet["rain"] == 0.8 and wet["birds"] < 0.2 and wet["crickets"] == 0
    assert audio.mix_levels(0.5, 0, 0, 1.0, snow=True)["birds"] == 0
    assert audio.thunder_active(0.8, 0) and audio.thunder_active(0, 0.7) and not audio.thunder_active(0.2, 0.2)
    gd = audio.ambience_gd(_proj())
    parser.parse(gd)
    for k in ("WIND_BASE", "WIND_GAIN", "WIND_STORM", "THUNDER_RAIN_MIN", "THUNDER_STORM_MIN"):
        assert f"const {k} := {getattr(audio, k)}" in gd, k


def test_export_wires_everything_no_project_godot(tmp_path):
    p = _proj(cycle_minutes=15, time_h=7, cloud_dark=0.8); p.ambience.enabled = True
    p.weather.enabled = True; p.weather.kind = "rain"; p.weather.intensity = 0.9
    out = tmp_path / "x.zip"; L.export_levels(p, str(out), 65, 256)
    z = zipfile.ZipFile(out); n = set(z.namelist())
    need = {"tools/ambience.gd", "tools/day_cycle.gd", "audio/wind.wav", "audio/rain.wav", "audio/thunder1.wav", "audio/crickets.wav", "audio/birds.wav"}
    assert {f"World_Game/{x}" for x in need} <= n and not any(x.endswith("project.godot") for x in n)
    lv = z.read("World_Game/Level1/level.gd").decode()
    assert "day_cycle.gd" in lv and "ambience.gd" in lv and lv.index("day_cycle.gd") < lv.index("ambience.gd")


def test_no_rain_file_without_rain_weather(tmp_path):
    p = _proj(); p.ambience.enabled = True
    assert "audio/rain.wav" not in audio.files(p) and "audio/wind.wav" in audio.files(p)
    assert audio.files(Project()) == {}


def test_api():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    r = c.get("/api/audio/wind.wav"); assert r.status_code == 200 and r.content[:4] == b"RIFF"
    assert c.get("/api/audio/../x.wav").status_code in (404, 422)
    p = _proj(cycle_minutes=5)
    assert c.post("/api/mood/table", json=p.model_dump()).json()["n"] == 96
