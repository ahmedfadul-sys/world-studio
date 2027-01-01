import json
import numpy as np
import pytest
from PIL import Image
from fastapi.testclient import TestClient


@pytest.fixture()
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PLATFORMER_DATA_DIR", str(tmp_path))
    d = tmp_path / "textures" / "polyhaven" / "rock_01"
    d.mkdir(parents=True)
    (d / "source.json").write_text(json.dumps({"provider": "polyhaven", "id": "rock_01"}))
    for n in ("rock_01_diff_1k.jpg", "rock_01_nor_gl_1k.png", "rock_01_rough_1k.png"):
        Image.fromarray((np.random.rand(16, 16, 3) * 255).astype("uint8")).save(d / n)
    return tmp_path


def test_pack_endpoint_and_export_embeds_pbr(cache):
    from app import export, presets
    from app.main import app
    c = TestClient(app)
    assert c.get("/api/pack/polyhaven/rock_01/normal").status_code == 200
    assert c.get("/api/pack/polyhaven/missing_99/albedo").status_code == 404
    stage = presets.sample_stage()
    assert stage is not None
    stage.styles["main"].pack = "cc0:polyhaven/rock_01"
    import io, zipfile, struct
    z = zipfile.ZipFile(io.BytesIO(export.export_zip(stage)))
    glb = next(z.read(n) for n in z.namelist() if n.lower().endswith(".glb"))
    jl = struct.unpack("<I", glb[12:16])[0]
    g = json.loads(glb[20:20 + jl])
    assert any("normalTexture" in m for m in g["materials"])
    assert any("metallicRoughnessTexture" in m.get("pbrMetallicRoughness", {}) for m in g["materials"])
