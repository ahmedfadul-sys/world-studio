import json, zipfile, io
import numpy as np
import pytest
from app import zones as Z, build as B, export as E, presets
from app.schemas import Stage, Zone


def _stage(zs):
    s = presets.sample_spline(); s.zones = [Zone(**z) for z in zs]
    return s


def test_zone_items_inside_range_and_on_track():
    s = _stage([{"id": "e1", "kind": "enemy", "s0_m": 40, "s1_m": 120, "count": 6, "pattern": "line"}])
    b = B.build(s); z = b["zones"][0]; cl = b["cl"]
    assert len(z["items"]) == 6 and not z["outside"] and z["skipped"] == 0
    for it in z["items"]:                                                     # كل عنصر قرب الخط المركزي (تقريباً داخل عرض المسار)
        d = np.linalg.norm(cl["pos"][:, [0, 2]] - np.array([it["pos"][0], it["pos"][2]]), axis=1).min()
        assert d < 1.0
    ss = [np.argmin(np.linalg.norm(cl["pos"] - np.array(it["pos"]), axis=1)) for it in z["items"]]
    assert [cl["s"][i] for i in ss] == sorted(cl["s"][i] for i in ss) and 38 < cl["s"][ss[0]] < 120 and cl["s"][ss[-1]] < 122


@pytest.mark.parametrize("pat", ["line", "random", "zigzag", "arc", "patrol"])
def test_patterns_deterministic_and_counted(pat):
    z = {"id": "z", "kind": "ring", "s0_m": 20, "s1_m": 80, "count": 9, "pattern": pat, "spread_m": 2.0, "arc_height_m": 5}
    a, b = B.build(_stage([z]))["zones"][0], B.build(_stage([z]))["zones"][0]
    assert len(a["items"]) == 9 and a["items"] == b["items"]
    if pat == "arc":
        ys = [i["pos"][1] for i in a["items"]]; assert max(ys) - min(ys[0], ys[-1]) > 3.0


def test_ground_only_zones_skip_gaps_but_rings_keep_them():
    s = presets.sample_spline(); s.points[3].gap_after = True; cl = B.build(s)["cl"]
    gap = np.flatnonzero(~cl["solid"])
    if len(gap) == 0:
        pytest.skip("لا فجوة في المثال")
    s0, s1 = float(cl["s"][gap[0]]) - 2, float(cl["s"][gap[-1]]) + 2
    for kind, expect_skip in (("enemy", True), ("ring", False)):
        s.zones = [Zone(id="g", kind=kind, s0_m=s0, s1_m=s1, count=30)]
        z = B.build(s)["zones"][0]
        assert (z["skipped"] > 0) == expect_skip


def test_outside_zone_warns_and_is_not_exported():
    s = _stage([{"id": "far", "kind": "enemy", "s0_m": 99999, "s1_m": 100050}])
    b = B.build(s); assert b["zones"][0]["outside"] and any("far" in w for w in b["warnings"])
    z = zipfile.ZipFile(io.BytesIO(E.export_zip(s))); t = z.read(f"World_Game/platformer/{s.name}/{s.name}.tscn").decode()
    assert "Zone_far" not in t


def test_preview_payload_has_zones_without_chunks():
    p = B.preview_payload(_stage([{"id": "e1", "kind": "enemy", "s0_m": 30, "s1_m": 90, "count": 3}]))
    assert p["zones"][0]["count"] == 3 and "chunks" not in p["zones"][0] and len(p["zones"][0]["items"]) == 3


def test_export_nodes_groups_and_shape_resources():
    s = _stage([{"id": "e1", "kind": "enemy", "s0_m": 30, "s1_m": 130, "count": 5, "enemy_type": "Motobug", "pattern": "patrol", "patrol_m": 6},
                {"id": "r1", "kind": "ring", "s0_m": 140, "s1_m": 180, "count": 8, "pattern": "arc"}])
    z = zipfile.ZipFile(io.BytesIO(E.export_zip(s))); t = z.read(f"World_Game/platformer/{s.name}/{s.name}.tscn").decode()
    assert "Zones" in t and 'groups=["zone_enemy"]' in t and 'groups=["spawn_enemy"]' in t and 'groups=["spawn_ring"]' in t
    assert 'metadata/enemy_type = "Motobug"' in t and t.count("type=\"BoxShape3D\"") >= 7 and "metadata/patrol_m" in t
    n_sub = t.count("[sub_resource"); steps = int(t.split("load_steps=")[1].split(" ")[0])
    assert steps >= n_sub + t.count("[ext_resource")                       # load_steps يغطي كل الموارد
    meta = json.loads(z.read(f"World_Game/platformer/{s.name}/stage.json")); assert len(meta["zones"]) == 2
    assert not any(n.endswith("project.godot") for n in z.namelist())


def test_stage_roundtrip_with_zones():
    s = _stage([{"id": "e1", "kind": "hazard", "s0_m": 10, "s1_m": 20}])
    assert Stage.model_validate_json(s.model_dump_json()).zones[0].kind == "hazard"
    assert Stage(**{**presets.sample_spline().model_dump(), "zones": []}).zones == []        # ملفات قديمة بلا مناطق


def test_single_enemy_exact_position_and_lateral():
    import math
    a = B.build(_stage([{"id": "e", "kind": "enemy", "s0_m": 20, "s1_m": 20, "pattern": "single", "lateral_m": 2.0, "enemy_type": "wolf", "patrol_m": 6}]))["zones"][0]
    b = B.build(_stage([{"id": "e", "kind": "enemy", "s0_m": 20, "s1_m": 20, "pattern": "single"}]))["zones"][0]
    assert len(a["items"]) == 1 and a["count"] == 1 and not a["outside"] and len(a["chunks"]) == 1
    assert abs(math.dist(a["items"][0]["pos"], b["items"][0]["pos"]) - 2.0) < 0.05
    assert a["items"][0]["patrol_m"] == 6.0
