import io, json, zipfile
from studio.bridge import merge_buildings_into_levels

def _zip():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("World_Game/Level1/level.json", json.dumps({"origin_m": [100, 200], "size_m": [50, 50], "boundary_m": None}))
        z.writestr("World_Game/Level1/Level1.tscn", '[gd_scene load_steps=4 format=3]\n\n[ext_resource type="Script" path="res://x" id="2_script"]\n\n[node name="Level1" type="Node3D"]\n')
        z.writestr("World_Game/Level1/terrain.glb", b"x")
    return b.getvalue()

def test_building_goes_into_level(tmp_path):
    (tmp_path / "sites" / "a").mkdir(parents=True)
    (tmp_path / "sites/a/a.glb").write_bytes(b"glb")
    rows = [{"id": "a", "x": 110, "y": 220, "z": 5, "yaw_deg": 0, "model": "sites/a/a.glb"},
            {"id": "far", "x": 900, "y": 900, "z": 0, "model": "sites/a/a.glb"}]
    out, warns = merge_buildings_into_levels(_zip(), rows, tmp_path)
    z = zipfile.ZipFile(io.BytesIO(out))
    t = z.read("World_Game/Level1/Level1.tscn").decode()
    assert "load_steps=5" in t and "buildings/a.glb" in t
    assert "10.0000, 5.0000, -20.0000" in t
    assert z.read("World_Game/Level1/buildings/a.glb") == b"glb"
    assert len(warns) == 1 and not any(n.endswith("project.godot") for n in z.namelist())
