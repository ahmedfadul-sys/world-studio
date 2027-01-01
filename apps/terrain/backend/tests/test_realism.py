from app import godotenv, realism
from app.schemas import Project
from gdtoolkit.parser import parser


def _env(q):
    p = Project(); p.lighting.quality = q
    parts = godotenv.scene_parts(godotenv.lighting_for(p), 5000)
    return parts, [b for b in parts["sub"].split("\n\n") if 'type="Environment"' in b][0]


def test_catalog_has_32_unique_terms():
    assert len(realism.CATALOG) == 32 and [c[0] for c in realism.CATALOG] == list(range(1, 33))


def test_high_has_gi_ssr_ssil_volumetric_and_auto_exposure_no_duplicates():
    parts, env = _env("high")
    for k in ("sdfgi_enabled = true", "ssil_enabled = true", "ssr_enabled = true", "volumetric_fog_enabled = true", "adjustment_enabled = true"):
        assert k in env
    assert parts["cam_line"] and "CameraAttributesPractical" in parts["sub"]
    assert "light_angular_distance" in parts["sun"]
    keys = [l.split(" = ")[0] for l in env.splitlines() if " = " in l]
    assert len(keys) == len(set(keys))


def test_low_is_compatibility_safe():
    parts, env = _env("low")
    assert "sdfgi" not in env and "ssr_" not in env and "ssil" not in env and not parts["cam_line"]


def test_mood_fog_wins_over_realism():
    p = Project(); p.lighting.quality = "high"; p.mood.enabled = True
    parts = godotenv.scene_parts(godotenv.lighting_for(p), 5000)
    env = [b for b in parts["sub"].split("\n\n") if 'type="Environment"' in b][0]
    assert env.count("\nfog_density = ") == 1 and env.count("\nvolumetric_fog_density = ") == 1


def test_runtime_script_parses_every_quality():
    for q in ("low", "medium", "high"):
        parser.parse(realism.realism_gd(q))
