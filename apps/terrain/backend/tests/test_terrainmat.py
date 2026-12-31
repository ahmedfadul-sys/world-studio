import io, json, zipfile
import cv2
import numpy as np
from gdtoolkit.parser import parser
from app import terrainmat as T, levels as L, materials as M, glb as G
from app.schemas import Project, Level, Material, Surface


def _proj_with_pack(tmp_path):
    d = tmp_path / "rock_pack"
    d.mkdir()
    rng = np.random.default_rng(1)
    cv2.imwrite(str(d / "rock_diff_1k.jpg"), rng.integers(0, 255, (256, 256, 3), dtype=np.uint8))
    cv2.imwrite(str(d / "rock_nor_gl_1k.png"), np.full((256, 256, 3), (255, 100, 100), np.uint8))   # BGR → R=100 G=100 B=255
    cv2.imwrite(str(d / "rock_rough_1k.jpg"), np.full((256, 256), 200, np.uint8))
    cv2.imwrite(str(d / "rock_disp_1k.jpg"), np.full((256, 256), 60, np.uint8))
    cv2.imwrite(str(d / "rock_nor_dx_1k.png"), np.zeros((256, 256, 3), np.uint8))                   # يجب ألا يُختار
    p = Project(); p.world.size_x_m = 1000; p.world.size_y_m = 1000
    p.materials = [Material(id="rock", name="rock", color="#7b7468", pack=str(d), tile_m=8.0)]
    return p, str(d)


def test_find_map_prefers_gl_normal_and_finds_all(tmp_path):
    p, d = _proj_with_pack(tmp_path)
    lib = M.library(p)["rock"]
    assert T.find_map(lib, "normal").endswith("rock_nor_gl_1k.png")
    assert T.find_map(lib, "albedo").endswith("rock_diff_1k.jpg")
    assert T.find_map(lib, "rough").endswith("rock_rough_1k.jpg") and T.find_map(lib, "height").endswith("rock_disp_1k.jpg")


def test_layer_textures_pack_channels(tmp_path):
    p, _ = _proj_with_pack(tmp_path)
    ja, pn, rep = T.layer_textures(M.library(p)["rock"], p.surface)
    assert rep == {"flat": False, "normal": True, "rough": True, "height": True}
    a = cv2.imdecode(np.frombuffer(ja, np.uint8), cv2.IMREAD_COLOR)
    n = cv2.imdecode(np.frombuffer(pn, np.uint8), cv2.IMREAD_UNCHANGED)      # BGRA
    assert a.shape[:2] == (1024, 1024) and n.shape == (1024, 1024, 4)
    px = n[10, 10]
    assert abs(int(px[2]) - 100) <= 1 and abs(int(px[1]) - 100) <= 1          # R,G = normal
    assert abs(int(px[0]) - 200) <= 1 and abs(int(px[3]) - 60) <= 1           # B = roughness، A = height


def test_layer_textures_flat_color_and_dx_flip():
    mat = {"id": "x", "color": "#ff0000", "roughness_value": 0.5}
    ja, pn, rep = T.layer_textures(mat, Surface())
    assert rep["flat"] and cv2.imdecode(np.frombuffer(ja, np.uint8), cv2.IMREAD_COLOR).shape[:2] == (4, 4)
    n = cv2.imdecode(np.frombuffer(pn, np.uint8), cv2.IMREAD_UNCHANGED)
    assert abs(int(n[0, 0, 0]) - 127) <= 1 and (n[0, 0, 1], n[0, 0, 2]) == (128, 128)


def test_splats_normalized_and_oriented():
    class P:  # لوحة وزن: مادة a في النصف الشمالي (الصفوف العليا) وb في الجنوبي
        pass
    pt = P(); pt.shape = (65, 65)
    wa = np.zeros((65, 65), np.float32); wa[:32] = 1.0
    pt.W = {"a": wa, "b": 1.0 - wa}
    ids = T.pick_layers(pt)
    assert set(ids) == {"a", "b"}
    png = T.bake_splats(pt, ids, (128, 128))[0]
    s = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)      # BGRA
    ia, ib = ids.index("a"), ids.index("b")
    ch = lambda i: [2, 1, 0, 3][i]
    assert s[5, 64, ch(ia)] > 250 and s[120, 64, ch(ib)] > 250 and s[5, 64, ch(ib)] < 5
    assert abs(int(s[64, 64, 2]) + int(s[64, 64, 1]) - 255) <= 3                # المجموع ≈ 1 على الحد


def test_pick_layers_limits_to_max():
    class P: pass
    pt = P(); pt.shape = (9, 9)
    pt.W = {f"m{i}": np.full((9, 9), 1.0 / 12, np.float32) + (i * 0.001) for i in range(12)}
    assert len(T.pick_layers(pt)) == T.MAX_LAYERS


def test_shader_structure():
    sh = T.build_shader(5, 2, Surface())
    assert sh.count("uniform sampler2D alb_") == 5 and sh.count("uniform sampler2D nrh_") == 5 and sh.count("uniform sampler2D splat_") == 2
    assert "w[4] = splat_1_s.r;" in sh and "lay(alb_4, nrh_4, tile_4" in sh
    assert sh.count("{") == sh.count("}") and sh.count("(") == sh.count(")")
    assert "smoothstep(0.82, 0.55" not in sh            # حواف معكوسة غير معرّفة
    assert not any("\u0600" <= ch <= "\u06ff" for ch in sh)


def test_setup_script_parses():
    parser.parse(T.SETUP_GD)
    parser.parse(L._GD)


def test_level_export_includes_pbr_files_and_hook(tmp_path):
    p, _ = _proj_with_pack(tmp_path)
    p.paint.default_material = "rock"
    p.levels = [Level(id="a", x_m=0, y_m=0, w_m=500, h_m=500), Level(id="b", x_m=500, y_m=0, w_m=500, h_m=500)]
    out = tmp_path / "w.zip"
    rep = L.export_levels(p, str(out), 65, 256)
    z = zipfile.ZipFile(out)
    names = set(z.namelist())
    assert "World_Game/tools/terrain_pbr.gd" in names
    for k in ("Level1", "Level2"):
        for f in ("splat_0.png", "tf_terrain.gdshader", "terrain_pbr.json"):
            assert f"World_Game/{k}/{f}" in names
    cfg = json.loads(z.read("World_Game/Level1/terrain_pbr.json"))
    assert cfg["layers"] and all(f"World_Game/terrain_pbr/{l['albedo']}" in names and f"World_Game/terrain_pbr/{l['nrh']}" in names for l in cfg["layers"])
    assert any(l["tile_m"] == 8.0 for l in cfg["layers"])
    assert len([n for n in z.namelist() if n.endswith("rock_a.jpg")]) == 1      # مشتركة بين المراحل: تُكتب مرة واحدة
    assert "World_Game/project.godot" not in names and "terrain_pbr" in rep
    assert "tools/terrain_pbr.gd" in z.read("World_Game/Level1/level.gd").decode()
