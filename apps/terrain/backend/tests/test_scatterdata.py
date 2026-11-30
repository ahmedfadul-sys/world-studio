import json, zipfile
import numpy as np
from app import scatterdata as sd
from app.schemas import Project, Zone, ScatterSpecies, Level


def proj():
    p = Project(); p.world.size_x_m = 1000; p.world.size_y_m = 1000; p.world.chunk_size_m = 250
    p.zones = [Zone(id="z1", layer="forest", polygon=[(100, 100), (900, 100), (900, 900), (100, 900)], density=1.0, max_slope_deg=90)]
    p.scatter.species = [ScatterSpecies(id="oak", kind="tree", layer="forest", min_dist_m=15, max_count=3000, max_slope_deg=90)]
    return p


def test_compute_cap_and_roundtrip():
    r = sd.compute(proj(), 129, cap=300)
    assert len(r) == 1 and r[0].pts is not None
    a = sd.stack(r[0].pts)
    assert 0 < len(a) <= 300 and a.shape[1] == 5 and a.dtype == np.dtype("<f4")
    blob, chunks = sd.pack_chunks(a, 250)
    assert sum(c["count"] for c in chunks) == len(a)
    b = sd.unpack(blob)
    assert b.shape == a.shape
    for c in chunks:                                   # كل نسخة داخل قطعتها
        seg = b[c["offset"]:c["offset"] + c["count"]]
        assert (seg[:, 0] // 250 == c["cx"]).all() and (seg[:, 1] // 250 == c["cy"]).all()
    assert np.allclose(np.sort(a[:, 0]), np.sort(b[:, 0]))


def test_select_region_and_poly():
    r = sd.compute(proj(), 129, cap=500)[0]
    a = sd.select(r.pts, (0, 0, 500, 500))
    assert len(a) and a[:, 0].max() < 500 and a[:, 1].max() < 500
    tri = [(0, 0), (500, 0), (0, 500)]
    b = sd.select(r.pts, (0, 0, 500, 500), tri)
    assert 0 < len(b) < len(a) and (b[:, 0] + b[:, 1] <= 500.01).all()


def test_export_writes_scatter(tmp_path):
    from app import levels as L
    p = proj(); p.levels = [Level(id="a", x_m=0, y_m=0, w_m=500, h_m=500), Level(id="b", x_m=500, y_m=500, w_m=500, h_m=500)]
    out = tmp_path / "w.zip"
    r = L.export_levels(p, str(out), 65, 256)
    z = zipfile.ZipFile(out); names = z.namelist()
    idx = [json.loads(z.read(n)) for n in names if n.endswith("scatter/index.json")]
    assert len(idx) == 2 and all(i["species"][0]["count"] > 0 for i in idx)
    f = next(n for n in names if n.endswith(".tfs"))
    assert sd.unpack(z.read(f)).max() < 600
    assert all(m["scatter_instances"] > 0 for m in r["levels"])


def test_export_has_nature_loader_and_index_params(tmp_path):
    from app import levels as L
    p = proj(); p.lighting.quality = "low"; p.levels = [Level(id="a", x_m=0, y_m=0, w_m=500, h_m=500)]
    out = tmp_path / "w.zip"; L.export_levels(p, str(out), 65, 256)
    z = zipfile.ZipFile(out)
    assert "World_Game/tools/nature_loader.gd" in z.namelist()
    assert "nature_loader.gd" in z.read("World_Game/Level1/level.gd").decode()
    idx = json.loads(z.read("World_Game/Level1/scatter/index.json"))
    sp = idx["species"][0]
    assert idx["quality"] == "low" and idx["shadows"] is False and sp["cell_m"] == 64.0
    assert sp["lod_ranges_m"] == [42.0, 120.0, 312.0] and sp["ref_height_m"] == 10.0 and sp["wind_amp"] > 0
    assert all(c["count"] > 0 for c in sp["chunks"])


def test_godot_scripts_parse():
    import pytest
    pytest.importorskip("gdtoolkit")
    from gdtoolkit.parser import parser
    from app import naturegd, wind, levels, godotenv
    for src in (naturegd.NATURE_GD, levels._GD, wind.particles_gd(Project()), godotenv.FLY_GD):
        parser.parse(src)
