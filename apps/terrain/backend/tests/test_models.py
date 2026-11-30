import hashlib, io, json, tempfile, zipfile
from pathlib import Path
import numpy as np, pytest, trimesh
from PIL import Image
from app import models, texlib
from app.schemas import Project, Lighting, ScatterSpecies


def make_gltf_files():
    m = trimesh.creation.icosphere(subdivisions=5)                         # 20480 مثلثاً
    uv = np.c_[(np.arctan2(m.vertices[:, 1], m.vertices[:, 0]) / (2 * np.pi) + .5), (m.vertices[:, 2] + 1) / 2]
    img = Image.fromarray((np.random.RandomState(1).rand(1500, 1500, 3) * 255).astype("uint8"))
    m.visual = trimesh.visual.TextureVisuals(uv=uv, material=trimesh.visual.material.PBRMaterial(baseColorTexture=img))
    sc = trimesh.Scene(); sc.add_geometry(m, geom_name="rock")
    return sc.export(file_type="gltf")                                      # {'model.gltf', 'gltf_buffer_0.bin', ...}


class FakeClient:
    def __enter__(self): return self
    def __exit__(self, *a): return False


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("TERRAIN_DATA_DIR", str(tmp_path))
    return tmp_path


def patch_net(monkeypatch, lic="CC0", bad_rel=None, files=None):
    files = files or make_gltf_files()
    inc = {k: {"url": f"https://dl.polyhaven.org/{k}", "md5": hashlib.md5(v).hexdigest()} for k, v in files.items() if k != "model.gltf"}
    if bad_rel:
        inc[bad_rel] = {"url": "https://dl.polyhaven.org/x", "md5": "0" * 32}
    main = files["model.gltf"]
    def _get(c, url, binary=False, limit=0):
        if url.endswith("/info/rock_a"): return {"name": "Rock A", "license": lic, "authors": {"Rob": "All"}, "categories": ["nature", "rocks"], "tags": ["rock"]}
        if url.endswith("/files/rock_a"): return {"gltf": {"1k": {"gltf": {"url": "https://dl.polyhaven.org/model.gltf", "md5": hashlib.md5(main).hexdigest(), "include": inc}}}}
        if binary:
            name = url.rsplit("/", 1)[1]
            return main if name == "model.gltf" else files.get(name, b"x")
        raise AssertionError(url)
    monkeypatch.setattr(models, "_get", _get)
    monkeypatch.setattr(models, "make_client", lambda: FakeClient())


def test_kind_detection():
    assert models.kind_of(["nature", "trees"]) == "tree" and models.kind_of(["rocks"]) == "rock" and models.kind_of(["plants"]) == "plant" and models.kind_of(["furniture"]) == "other"


def test_fetch_cache_and_optimize(env, monkeypatch):
    patch_net(monkeypatch)
    r = models.fetch("rock_a")
    assert r["kind"] == "rock" and r["authors"] == ["Rob"] and not r["cached"]
    assert models.fetch("rock_a")["cached"]
    rep = models.ensure_optimized("rock_a", "low")
    lods = [l["triangles"] for l in rep["lods"]]
    assert lods[0] <= 500 and lods[0] > lods[1] > lods[2] >= 1 and rep["source_triangles"] == 20480
    assert rep["texture_max_px"] == 512
    scene = trimesh.load(str(models.lod_path("rock_a", "low")), force="scene")
    assert {n.split("_")[0] for n in scene.geometry} == {"lod0", "lod1", "lod2"}
    assert min(g.vertices[:, 1].min() for g in scene.geometry.values()) >= -1e-6        # القاعدة عند y=0
    # تشغيل ثانٍ من الكاش؛ وجودة أخرى تُنتج ملفاً مستقلاً
    assert models.ensure_optimized("rock_a", "low") == rep
    assert models.ensure_optimized("rock_a", "medium")["lods"][0]["triangles"] > lods[0]


def test_rejects_non_cc0_and_unsafe_paths(env, monkeypatch):
    patch_net(monkeypatch, lic="CC-BY")
    with pytest.raises(texlib.TexError): models.fetch("rock_a")
    patch_net(monkeypatch, bad_rel="../evil.bin")
    with pytest.raises(texlib.TexError): models.fetch("rock_a")
    assert not (models.models_root() / "rock_a").exists() and not list(models.models_root().glob("*.part"))
    for bad in ("/etc/x", "a/../b", "a//b", "a;b"):
        with pytest.raises(texlib.TexError): models.safe_rel(bad)
    with pytest.raises(texlib.TexError): models.fetch("../x")


def test_export_includes_models_and_credits(env, monkeypatch, tmp_path):
    from app import levels as L
    from app.schemas import Level
    patch_net(monkeypatch); models.fetch("rock_a")
    p = Project(); p.world.size_x_m = 2000; p.world.size_y_m = 2000
    p.levels = [Level(id="a", x_m=0, y_m=0, w_m=1000, h_m=1000)]
    p.lighting = Lighting(quality="low")
    p.scatter.species = [ScatterSpecies(id="s1", name="صخر", kind="rock", layer="rocks", model="rock_a"), ScatterSpecies(id="s2", kind="tree", model="missing_one")]
    out = tmp_path / "w.zip"
    r = L.export_levels(p, str(out), 65, 256)
    z = zipfile.ZipFile(out); names = set(z.namelist())
    assert "World_Game/nature/rock_a/rock_a.glb" in names and "World_Game/nature/rock_a/info.json" in names
    assert "rock_a" in z.read("World_Game/CREDITS.txt").decode() and r["models"] == ["rock_a"]
    assert r["note"] and "missing_one" in r["note"]
