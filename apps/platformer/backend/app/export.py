"""تصدير مرحلة لـ Godot: World_Game/platformer/<Name>/ {<Name>.tscn, stage.glb, background.glb, stage.json, stage_loader.gd}.
لا يتضمن project.godot. التصادم يُنشأ وقت التشغيل من شبكة المسار (stage_loader.gd) فلا حاجة لإعدادات يدوية."""
from __future__ import annotations
import io, json, math, zipfile
import numpy as np
import trimesh
from trimesh.visual import TextureVisuals
from trimesh.visual.material import PBRMaterial
from . import build as build_mod, packs, textures
from .schemas import Stage

ROOT = "World_Game/platformer"


def _hex_rgb(h: str):
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def _pack_maps(ref):
    """(albedo, normal, metallicRoughness) من حزمة CC0 المنزَّلة، أو None إن لم تتوفر (فتعود الخامة الإجرائية)."""
    from PIL import Image
    alb = packs.find(ref, "albedo")
    if not alb:
        return None
    nor, rgh = packs.find(ref, "normal"), packs.find(ref, "rough")
    a = Image.open(alb).convert("RGB")
    n = Image.open(nor).convert("RGB") if nor else None
    mr = None
    if rgh:                                   # glTF: G = roughness, B = metallic
        r = Image.open(rgh).convert("L").resize(a.size)
        z = Image.new("L", a.size, 0)
        mr = Image.merge("RGB", (z, r, z))
    return a, n, mr


def _mat(meta: dict) -> PBRMaterial:
    alpha = float(meta.get("alpha", 1.0))
    pm = _pack_maps(meta.get("pack"))
    if pm:
        kw = dict(baseColorTexture=pm[0], roughnessFactor=1.0 if pm[2] else float(meta["rough"]), metallicFactor=0.0, doubleSided=False, name=f'TF_{meta["style"]}_{meta["part"]}')
        if pm[1]:
            kw["normalTexture"] = pm[1]
        if pm[2]:
            kw["metallicRoughnessTexture"] = pm[2]
        if alpha < 0.999:
            kw.update(alphaMode="BLEND", baseColorFactor=[1, 1, 1, alpha])
        return PBRMaterial(**kw)
    kw = dict(baseColorTexture=textures.image(meta["surface"], meta["a"], meta["b"]), roughnessFactor=float(meta["rough"]), metallicFactor=0.6 if meta["surface"] == "metal" else 0.0,
              doubleSided=False, name=f'TF_{meta["style"]}_{meta["part"]}')
    if alpha < 0.999:
        kw.update(alphaMode="BLEND", baseColorFactor=[1, 1, 1, alpha])
    return PBRMaterial(**kw)


def track_glb(b: dict) -> bytes:
    sc = trimesh.Scene()
    for key, m in b["track"].items():
        tm = trimesh.Trimesh(vertices=m["pos"], faces=m["idx"], vertex_normals=m["normal"], process=False)
        tm.visual = TextureVisuals(uv=m["uv"], material=_mat(m["meta"]))
        sc.add_geometry(tm, geom_name=key.replace(":", "_"), node_name=key.replace(":", "_"))
    if b["ground"] is not None:
        g = b["ground"]
        tm = trimesh.Trimesh(vertices=g["pos"], faces=g["idx"], vertex_normals=g["normal"], process=False)
        tm.visual = TextureVisuals(uv=g["uv"], material=_mat(g["meta"]))
        sc.add_geometry(tm, geom_name="Ground", node_name="Ground")
    return sc.export(file_type="glb")


def background_glb(b: dict, stage: Stage) -> bytes | None:
    if not b["decor"]:
        return None
    sc = trimesh.Scene()
    kinds = {l.id: l.kind for l in stage.decor}
    for lid, m in b["decor"].items():
        tm = trimesh.Trimesh(vertices=m["pos"], faces=m["idx"], process=False)
        rgba = np.concatenate([(m["color"] * 255).astype(np.uint8), np.full((len(m["pos"]), 1), 255, np.uint8)], 1)
        tm.visual = trimesh.visual.ColorVisuals(mesh=tm, vertex_colors=rgba)
        nm = f"Decor_{kinds.get(lid, 'x')}_{lid}"
        sc.add_geometry(tm, geom_name=nm, node_name=nm)
    return sc.export(file_type="glb")


def sun_rows(az_deg: float, el_deg: float) -> tuple:
    az, el = math.radians(az_deg), math.radians(max(0.0, min(90.0, el_deg)))
    s = (math.sin(az) * math.cos(el), math.sin(el), -math.cos(az) * math.cos(el))
    up = (0.0, 1.0, 0.0) if abs(s[1]) < 0.9999 else (0.0, 0.0, -1.0)
    x = (up[1] * s[2] - up[2] * s[1], up[2] * s[0] - up[0] * s[2], up[0] * s[1] - up[1] * s[0])
    n = math.sqrt(sum(c * c for c in x)) or 1.0
    x = tuple(c / n for c in x)
    y = (s[1] * x[2] - s[2] * x[1], s[2] * x[0] - s[0] * x[2], s[0] * x[1] - s[1] * x[0])
    return tuple(r for i in range(3) for r in (x[i], y[i], s[i]))


def _col(h: str) -> str:
    r, g, b = _hex_rgb(h)
    return f"Color({r:.3f}, {g:.3f}, {b:.3f}, 1)"


LOADER_GD = '''extends Node3D
## محمّل مرحلة المنصات: يضيف تصادماً للمسار وقت التشغيل ويضبط ألوان الخلفية، ويوفّر دوال للمسار تخدم لعبتك.
## نقطة البداية: عقدة PlayerStart (Marker3D). علامات المرحلة (checkpoint/spring/ring/goal...) تحت عقدة Markers.
@export var collision := true
@export var collision_layer := 1
var data: Dictionary = {}
var _pos: Array = []

func _ready() -> void:
	var base := scene_file_path.get_base_dir()
	var f := FileAccess.open(base + "/stage.json", FileAccess.READ)
	if f:
		data = JSON.parse_string(f.get_as_text())
		f.close()
	_pos = data.get("path", {}).get("pos", [])
	var track := get_node_or_null("Track")
	if collision and track:
		_add_collision(track)
	var bg := get_node_or_null("Background")
	if bg:
		_fix_vertex_colors(bg)

func _add_collision(root: Node) -> void:
	for n in root.find_children("*", "MeshInstance3D", true, false):
		var mi := n as MeshInstance3D
		if mi.mesh == null or mi.name.begins_with("Ground_sea"):
			continue
		mi.create_trimesh_collision()
		for c in mi.get_children():
			if c is StaticBody3D:
				c.collision_layer = collision_layer

func _fix_vertex_colors(root: Node) -> void:
	for n in root.find_children("*", "MeshInstance3D", true, false):
		var mi := n as MeshInstance3D
		if mi.mesh == null:
			continue
		for i in mi.mesh.get_surface_count():
			var m := mi.mesh.surface_get_material(i)
			if m is BaseMaterial3D:
				var mm := (m as BaseMaterial3D).duplicate() as BaseMaterial3D
				mm.vertex_color_use_as_albedo = true
				mm.roughness = 1.0
				if mi.name.begins_with("Decor_cloud"):
					mm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
				mi.set_surface_override_material(i, mm)

func path_length() -> float:
	return float(data.get("path", {}).get("length_m", 0.0))

## نقطة على المسار عند مسافة s (م): {pos, forward, up, right, width}
func path_point(s: float) -> Dictionary:
	var P: Dictionary = data.get("path", {})
	var ss: Array = P.get("s", [])
	if ss.size() < 2:
		return {}
	s = clampf(s, 0.0, float(ss[ss.size() - 1]))
	var lo := 0
	var hi := ss.size() - 1
	while hi - lo > 1:
		var mid := (lo + hi) / 2
		if float(ss[mid]) <= s:
			lo = mid
		else:
			hi = mid
	var t := inverse_lerp(float(ss[lo]), float(ss[hi]), s)
	var a := _v(P["pos"][lo])
	var b := _v(P["pos"][hi])
	return {"pos": a.lerp(b, t), "forward": _v(P["f"][lo]).lerp(_v(P["f"][hi]), t).normalized(), "up": _v(P["u"][lo]).lerp(_v(P["u"][hi]), t).normalized(),
		"right": _v(P["r"][lo]).lerp(_v(P["r"][hi]), t).normalized(), "width": lerpf(float(P["width"][lo]), float(P["width"][hi]), t)}

## أقرب مسافة s على المسار لنقطة عالمية (لتتبع اللاعب على المسار)
func closest_s(world_pos: Vector3) -> float:
	var P: Dictionary = data.get("path", {})
	var best := INF
	var best_s := 0.0
	var pos: Array = P.get("pos", [])
	var ss: Array = P.get("s", [])
	for i in pos.size():
		var d := world_pos.distance_squared_to(_v(pos[i]))
		if d < best:
			best = d
			best_s = float(ss[i])
	return best_s

func _v(a: Array) -> Vector3:
	return Vector3(a[0], a[1], a[2])
'''


def _basis(f, u):
    f, u = np.array(f), np.array(u)
    r = np.cross(f, u); r /= np.linalg.norm(r) or 1
    return (f[0], u[0], r[0], f[1], u[1], r[1], f[2], u[2], r[2])


def _safe(s: str, default: str = "n") -> str:
    return "".join(c if c.isalnum() or c == "_" else "_" for c in s) or default


def zone_nodes(zones: list[dict]) -> tuple[list[str], list[str]]:
    """(sub_resources, nodes) لعقدة Zones: لكل منطقة Area3D بصناديق تتبع المسار (group zone_<النوع>) وتحتها Marker3D لكل عنصر (group spawn_<النوع>)."""
    subs: list[str] = []
    nodes = ['[node name="Zones" type="Node3D" parent="."]', ""]
    for z in zones:
        if z["outside"]:
            continue
        zn = "Zone_" + _safe(z["id"])
        nodes += [f'[node name="{zn}" type="Area3D" parent="Zones" groups=["zone_{z["kind"]}"]]', f'metadata/kind = "{z["kind"]}"', f'metadata/label = "{z["label"]}"',
                  f'metadata/enemy_type = "{z["enemy_type"]}"', f'metadata/pattern = "{z["pattern"]}"', f"metadata/s0 = {z['s0']:.2f}", f"metadata/s1 = {z['s1']:.2f}", ""]
        for i, c in enumerate(z["chunks"]):
            rid = f"zbox_{_safe(z['id'])}_{i}"
            subs += [f'[sub_resource type="BoxShape3D" id="{rid}"]', f"size = Vector3({c['size'][0]:.2f}, {c['size'][1]:.2f}, {c['size'][2]:.2f})", ""]
            p = c["pos"]
            nodes += [f'[node name="Box{i}" type="CollisionShape3D" parent="Zones/{zn}"]', f"transform = Transform3D({', '.join(f'{v:.5f}' for v in _basis(c['forward'], c['up']))}, {p[0]:.3f}, {p[1]:.3f}, {p[2]:.3f})",
                      f'shape = SubResource("{rid}")', ""]
        for i, it in enumerate(z["items"]):
            p = it["pos"]
            nodes += [f'[node name="{_safe(z["kind"])}{i + 1}" type="Marker3D" parent="Zones/{zn}" groups=["spawn_{z["kind"]}"]]',
                      f"transform = Transform3D({', '.join(f'{v:.5f}' for v in _basis(it['forward'], it['up']))}, {p[0]:.3f}, {p[1]:.3f}, {p[2]:.3f})",
                      f'metadata/kind = "{z["kind"]}"', f'metadata/enemy_type = "{z["enemy_type"]}"', f"metadata/patrol_m = {it['patrol_m']:.2f}", ""]
    return subs, nodes


def tscn(stage: Stage, has_bg: bool, start: dict | None, markers: list[dict], size_m: float, zones: list[dict] | None = None) -> str:
    name, sk = stage.name, stage.sky
    zsubs, znodes = zone_nodes(zones or [])
    n_ext = 3 + (1 if has_bg else 0) + len([s for s in zsubs if s.startswith("[sub_resource")])
    rows = ", ".join(f"{v:.5f}" for v in sun_rows(sk.sun_azimuth_deg, sk.sun_elevation_deg))
    out = [f'[gd_scene load_steps={n_ext + 3} format=3]', "",
           f'[ext_resource type="PackedScene" path="res://{ROOT}/{name}/stage.glb" id="1_track"]',
           f'[ext_resource type="Script" path="res://{ROOT}/{name}/stage_loader.gd" id="2_script"]']
    if has_bg:
        out.append(f'[ext_resource type="PackedScene" path="res://{ROOT}/{name}/background.glb" id="3_bg"]')
    out += ["", '[sub_resource type="ProceduralSkyMaterial" id="sky_mat"]',
            f"sky_top_color = {_col(sk.top)}", f"sky_horizon_color = {_col(sk.horizon)}", f"ground_horizon_color = {_col(sk.horizon)}", f"ground_bottom_color = {_col(sk.fog_color)}",
            "sun_angle_max = 25.0", "",
            '[sub_resource type="Sky" id="sky"]', 'sky_material = SubResource("sky_mat")', "",
            '[sub_resource type="Environment" id="env"]', "background_mode = 2", 'sky = SubResource("sky")', "ambient_light_source = 3", f"ambient_light_energy = {sk.ambient:.3f}",
            "reflected_light_source = 2", "tonemap_mode = 3", "adjustment_enabled = true", "adjustment_contrast = 1.06", "adjustment_saturation = 1.08",
            "glow_enabled = true", "glow_intensity = 0.5", "glow_hdr_threshold = 1.15", "glow_blend_mode = 2",
            "ssao_enabled = true", "ssao_radius = 2.0", "ssao_intensity = 2.0", "ssao_light_affect = 0.15", "fog_sun_scatter = 0.15", "fog_enabled = true", f"fog_light_color = {_col(sk.fog_color)}", f"fog_density = {sk.fog_density:.6f}", "fog_sky_affect = 0.4", "",
            *zsubs,
            f'[node name="{name}" type="Node3D"]', 'script = ExtResource("2_script")', "",
            '[node name="Track" parent="." instance=ExtResource("1_track")]', ""]
    if has_bg:
        out += ['[node name="Background" parent="." instance=ExtResource("3_bg")]', ""]
    out += ['[node name="Sun" type="DirectionalLight3D" parent="."]', f"transform = Transform3D({rows}, 0, 0, 0)", f"light_color = {_col(sk.sun_color)}", f"light_energy = {sk.sun_energy:.3f}",
            "shadow_enabled = true", "directional_shadow_blend_splits = true", "shadow_bias = 0.04", "shadow_normal_bias = 1.4", "shadow_blur = 1.2", "light_angular_distance = 0.5", f"directional_shadow_max_distance = {min(400.0, max(80.0, size_m)):.0f}", "",
            '[node name="WorldEnvironment" type="WorldEnvironment" parent="."]', 'environment = SubResource("env")', "",
            '[node name="Markers" type="Node3D" parent="."]', ""]
    for m in markers:
        p, f, u = m["pos"], np.array(m["forward"]), np.array(m["up"])
        r = np.cross(f, u); r /= np.linalg.norm(r) or 1
        basis = (f[0], u[0], r[0], f[1], u[1], r[1], f[2], u[2], r[2])
        safe = "".join(c if c.isalnum() or c == "_" else "_" for c in m["id"]) or "m"
        out += [f'[node name="{safe}" type="Marker3D" parent="Markers"]', f"transform = Transform3D({', '.join(f'{v:.5f}' for v in basis)}, {p[0]:.3f}, {p[1]:.3f}, {p[2]:.3f})",
                f'metadata/kind = "{m["kind"]}"', f'metadata/label = "{m["label"]}"', ""]
    out += znodes
    if start is not None:
        p = start["pos"]
        out += ['[node name="PlayerStart" type="Marker3D" parent="."]', f"transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, {p[0]:.3f}, {p[1] + 1.0:.3f}, {p[2]:.3f})", ""]
    return "\n".join(out)


def export_zip(stage: Stage) -> bytes:
    b = build_mod.build(stage)
    cl = b["cl"]
    if len(cl["pos"]) == 0:
        raise ValueError("المرحلة فارغة: أضف قطعة واحدة على الأقل")
    k = max(1, len(cl["pos"]) // 4000)
    sub = slice(None, None, k)
    path = {"pos": cl["pos"][sub].round(3).tolist(), "f": cl["f"][sub].round(4).tolist(), "u": cl["u"][sub].round(4).tolist(), "r": cl["r"][sub].round(4).tolist(),
            "width": cl["width"][sub].round(3).tolist(), "s": cl["s"][sub].round(3).tolist(), "solid": cl["solid"][sub].tolist(), "length_m": b["stats"]["length_m"]}
    pieces = [{"id": p.id, "name": p.name, "kind": p.kind, "style": p.style} for p in stage.segs()]
    start = next((m for m in b["markers"] if m["kind"] == "start"), None) or {"pos": [float(x) for x in cl["pos"][0]]}
    meta = {"format": 1, "name": stage.name, "coordinate_system": "Y up, metres; the path starts at the origin heading +X; right = forward x up",
            "path": path, "pieces": pieces, "markers": b["markers"], "zones": [{k: v for k, v in z.items() if k != "chunks"} for z in b["zones"]], "ground_y": b["ground_y"], "stats": b["stats"], "kill_y": b["ground_y"] - 20.0, "start": start}
    size_m = float(max(np.ptp(cl["pos"][:, 0]), np.ptp(cl["pos"][:, 2]), 100.0))
    base = f"{ROOT}/{stage.name}"
    bg = background_glb(b, stage)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{base}/stage.glb", track_glb(b))
        if bg:
            z.writestr(f"{base}/background.glb", bg)
        z.writestr(f"{base}/stage.json", json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
        z.writestr(f"{base}/stage_loader.gd", LOADER_GD)
        z.writestr(f"{base}/{stage.name}.tscn", tscn(stage, bool(bg), start, b["markers"], size_m, b["zones"]))
        z.writestr(f"{base}/stage_source.json", stage.model_dump_json(indent=1))
        z.writestr(f"{ROOT}/README.txt",
                   "انسخ مجلد World_Game إلى مشروع Godot (بجوار project.godot) ثم افتح platformer/<الاسم>/<الاسم>.tscn.\n"
                   "المسار والتصادم والسماء والضوء والخلفية جاهزة. لا يوجد لاعب: استعمل متحكمك الخاص وضعه عند PlayerStart.\n"
                   "عقدة الجذر (stage_loader.gd) توفّر: path_point(s) و closest_s(pos) و path_length() لمتابعة اللاعب على المسار، و data (محتوى stage.json).\n"
                   "العلامات (Marker3D، محور X المحلي = اتجاه المسار، Y = أعلى) تحت Markers وفيها metadata/kind = start|goal|checkpoint|spring|ring|enemy|hazard|item.\n"
                   "المناطق: عقدة Zones تحتها Area3D لكل منطقة (مجموعة zone_enemy|zone_ring|…، بيانات kind/label/enemy_type/s0/s1)، وتحتها Marker3D لكل عنصر موزَّع\n"
                   "(مجموعة spawn_enemy|spawn_ring|…، وبيانات enemy_type وpatrol_m). اربط spawn_* بأعدائك وعملاتك، واستعمل Area3D كمشغّل نشاط/تفعيل.\n"
                   "stage_source.json هو ملف المشروع: افتحه في أداة «منصات ثلاثية» لتعديل المرحلة.\n")
    return buf.getvalue()
