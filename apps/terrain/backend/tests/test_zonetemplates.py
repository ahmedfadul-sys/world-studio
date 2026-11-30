import numpy as np
from app import zonetemplates as zt, materials
from app.schemas import Project, Zone, ScatterSpecies
from app.terrain import engine_for, grid_axes


def test_templates_valid_against_schema():
    ids = set()
    for t in zt.TEMPLATES:
        assert t["id"] not in ids; ids.add(t["id"])
        z = Zone(id="z", polygon=[(0, 0), (10, 0), (10, 10)], **t["zone"])
        assert z.mat_main in materials.BUILTIN and z.mat_second in materials.BUILTIN
        for sp in t["species"]:
            ScatterSpecies(id=f"{t['id']}_{sp['key']}", name=sp["name"], kind=sp["kind"], layer=t["zone"]["layer"], min_dist_m=sp["min_dist_m"],
                           scale_min=sp["scale"][0], scale_max=sp["scale"][1], max_slope_deg=sp["max_slope_deg"], max_count=sp["max_count"])


def test_pick_model_prefers_kind_then_name():
    c = [{"id": "a", "name": "Fir Tree", "kind": "tree"}, {"id": "b", "name": "Oak", "kind": "tree"}, {"id": "r", "name": "Rock", "kind": "rock"}]
    assert zt.pick_model("tree", "oak", c) == "b" and zt.pick_model("tree", "", c) == "a" and zt.pick_model("rock", "x", c) == "r"
    assert zt.pick_model("grass", "grass", c) is None


def test_second_material_patches_inside_zone():
    p = Project(); p.world.size_x_m = p.world.size_y_m = 1000
    t = zt.get("plains")
    p.zones = [Zone(id="z", polygon=[(0, 0), (1000, 0), (1000, 1000), (0, 1000)], **{**t["zone"], "falloff_m": 0})]
    eng = engine_for(p, 129); xs, ys = grid_axes(1000, 1000, 129); Z = eng.grid(xs, ys)
    pt, _ = materials.paint(p, eng, Z, xs, ys)
    assert "mud" in pt.W and 0.1 < float(pt.W["mud"].mean()) < 0.6 and float(pt.W["grass"].mean()) > 0.3
    tot = sum(pt.W.values()); assert np.allclose(tot, 1.0, atol=1e-4)
    p.zones[0].mat_second = None
    pt2, _ = materials.paint(p, eng, Z, xs, ys)
    assert "mud" not in pt2.W or float(pt2.W["mud"].max()) == 0
