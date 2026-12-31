import json
from app import texlib

def test_legacy_cache_is_adopted_offline(tmp_path, monkeypatch):
    new, old = tmp_path / "new", tmp_path / "old"
    pk = old / "textures" / "polyhaven" / "rock_01"
    pk.mkdir(parents=True)
    (pk / "source.json").write_text(json.dumps({"provider": "polyhaven", "id": "rock_01"}))
    (pk / "a.jpg").write_bytes(b"x")
    monkeypatch.setenv("TERRAIN_DATA_DIR", str(new))
    monkeypatch.setenv("TERRAIN_TEXTURE_CACHE_DIRS", str(old / "textures"))
    monkeypatch.setattr(texlib, "make_client", lambda: (_ for _ in ()).throw(AssertionError("network used")))
    r = texlib.resolve_pack("cc0:polyhaven/rock_01")
    assert r and r.startswith(str(new)) and (new / "textures/polyhaven/rock_01/a.jpg").is_file()
    assert texlib.ensure(["cc0:polyhaven/rock_01"])[0]["ok"]
