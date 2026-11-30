"""سكربت Godot الذي يبني نثر المرحلة وقت التشغيل: MultiMesh لكل خلية ولكل مستوى LOD، وتبديل المستويات بمدى الرؤية، وربط شادر الرياح تلقائياً.

لا يتطلب أي إعداد يدوي: level.gd يُنشئ عقدة Nature ويستدعي build(). المسارات نسبية لمكان السكربت فيُدمج المجلد في أي مشروع.
"""

NATURE_GD = '''extends Node3D
## TerrainForge: يبني الأشجار والصخور والأعشاب (MultiMesh) من scatter/index.json.
## كل خلية = MultiMeshInstance3D لكل مستوى LOD؛ المدى بين begin/end يختار المستوى فلا يُرسم إلا ما حولك. الظل لـ LOD0 فقط.
## ملاحظة التصدير: أضف  *.tfs, *.json, *.gdshader  إلى «Filters to export non-resource files» في إعدادات التصدير.
const HEADER := 16
const STRIDE := 20   # 5 × float32: x, y(شمال), z(ارتفاع), yaw_rad, scale
const COL_RADIUS := 30.0   # أسطوانات التصادم تُنشأ لما حول اللاعب فقط (خفيف على الذاكرة)
const COL_FREE := 38.0
const COL_CELL := 16.0

## هدف التصادم: اللاعب. إن تُرك فارغاً: أول عقدة في المجموعة "player"، ثم عقدة باسم Player، ثم الكاميرا الحالية.
@export var target: Node3D
var _col: Array = []
var _active: Dictionary = {}
var _acc := 0.0

func build(level_dir: String, root_dir: String) -> void:
	var idx_path := level_dir + "/scatter/index.json"
	if not FileAccess.file_exists(idx_path):
		return
	var idx = JSON.parse_string(FileAccess.get_file_as_string(idx_path))
	if typeof(idx) != TYPE_DICTIONARY:
		push_warning("TerrainForge: scatter/index.json غير صالح")
		return
	var wind_shader: Shader = null
	var sh_path := root_dir + "/wind/wind_sway.gdshader"
	if bool(idx.get("wind", false)) and ResourceLoader.exists(sh_path):
		wind_shader = load(sh_path) as Shader
	for sp in idx.get("species", []):
		_species(sp, idx, level_dir, root_dir, wind_shader)

func _material(mesh: Mesh, sp: Dictionary, shader: Shader) -> Material:
	var src: Material = mesh.surface_get_material(0)
	if shader == null or float(sp.get("wind_amp", 0.0)) <= 0.0:
		return src
	var m := ShaderMaterial.new()
	m.shader = shader
	if src is BaseMaterial3D:
		var b := src as BaseMaterial3D
		if b.albedo_texture != null:
			m.set_shader_parameter("albedo_tex", b.albedo_texture)
		m.set_shader_parameter("albedo_color", b.albedo_color)
		m.set_shader_parameter("roughness", b.roughness)
	m.set_shader_parameter("ref_height", float(sp.get("ref_height_m", 10.0)))
	m.set_shader_parameter("sway_amp", float(sp.get("wind_amp", 0.05)))
	return m

func _species(sp: Dictionary, idx: Dictionary, level_dir: String, root_dir: String, wind_shader: Shader) -> void:
	var model := str(sp.get("model", ""))
	if model == "":
		return   # نوع بلا موديل: لا يُرسم (اختر موديلاً من مكتبة الطبيعة في الأداة)
	var glb := "%s/nature/%s/%s.glb" % [root_dir, model, model]
	if not ResourceLoader.exists(glb):
		push_warning("TerrainForge: الموديل غير موجود: " + glb)
		return
	var scene := load(glb) as PackedScene
	if scene == null:
		return
	var inst := scene.instantiate()
	var lods: Array = []
	for k in 3:
		var parts: Array = []
		for n in inst.find_children("lod%d_*" % k, "MeshInstance3D", true, false):
			var mi := n as MeshInstance3D
			if mi.mesh != null:
				parts.append({"mesh": mi.mesh, "mat": _material(mi.mesh, sp, wind_shader)})
		if parts.is_empty() and k > 0:
			parts = lods[k - 1]
		lods.append(parts)
	inst.free()
	if lods[0].is_empty():
		push_warning("TerrainForge: لا شبكات lod0 في " + glb)
		return
	var f := FileAccess.open(level_dir + "/scatter/" + str(sp["file"]), FileAccess.READ)
	if f == null:
		return
	var ranges: Array = sp.get("lod_ranges_m", [70, 200, 520])
	var shadows := bool(idx.get("shadows", true))
	# صورة بعيدة (Billboard) تبدأ حيث ينتهي LOD2 وتمتد حتى end_factor × مداه؛ تُرسم صورتها في الأداة من LOD0
	var imp_mesh: QuadMesh = null
	var imp = sp.get("impostor")
	if imp != null:
		var tex_path := "%s/nature/%s/%s" % [root_dir, model, str(imp["file"])]
		if ResourceLoader.exists(tex_path):
			var tex := load(tex_path) as Texture2D
			if tex != null:
				imp_mesh = QuadMesh.new()
				imp_mesh.size = Vector2(float(imp["width_m"]), float(imp["height_m"]))
				imp_mesh.center_offset = Vector3(0.0, float(imp["height_m"]) * 0.5, 0.0)
				var bm := StandardMaterial3D.new()
				bm.albedo_texture = tex
				bm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
				bm.alpha_scissor_threshold = 0.5
				bm.billboard_mode = BaseMaterial3D.BILLBOARD_FIXED_Y
				bm.billboard_keep_scale = true
				bm.cull_mode = BaseMaterial3D.CULL_DISABLED
				bm.roughness = 1.0
				imp_mesh.material = bm
	var cell_i := 0
	var cd = sp.get("collider")
	var cpos := PackedVector3Array()
	var cscl := PackedFloat32Array()
	for c in sp["chunks"]:
		var n := int(c["count"])
		f.seek(HEADER + int(c["offset"]) * STRIDE)
		var fl := f.get_buffer(n * STRIDE).to_float32_array()
		var buf := PackedFloat32Array()
		buf.resize(n * 12)
		for i in n:
			var x := fl[i * 5]
			var y := fl[i * 5 + 1]
			var z := fl[i * 5 + 2]
			var yaw := fl[i * 5 + 3]
			var s := fl[i * 5 + 4]
			var cs := cos(yaw) * s
			var sn := sin(yaw) * s
			var o := i * 12
			buf[o] = cs;  buf[o + 1] = 0.0; buf[o + 2] = sn;  buf[o + 3] = x
			buf[o + 4] = 0.0; buf[o + 5] = s;   buf[o + 6] = 0.0; buf[o + 7] = z
			buf[o + 8] = -sn; buf[o + 9] = 0.0; buf[o + 10] = cs; buf[o + 11] = -y
			if cd != null:
				cpos.append(Vector3(x, z, -y))
				cscl.append(s)
		for k in 3:
			if k > 0 and lods[k] == lods[k - 1]:
				continue   # نفس الشبكات: يكفي المدى الأوسع للمستوى السابق (يُمدَّد أدناه)
			var begin := 0.0 if k == 0 else float(ranges[k - 1])
			var end := float(ranges[k])
			var j := k + 1
			while j < 3 and lods[j] == lods[k]:
				end = float(ranges[j]); j += 1
			for p in lods[k]:
				var mm := MultiMesh.new()
				mm.transform_format = MultiMesh.TRANSFORM_3D
				mm.mesh = p["mesh"]
				mm.instance_count = n
				mm.buffer = buf
				var mmi := MultiMeshInstance3D.new()
				mmi.name = "%s_c%d_lod%d" % [sp.get("id", model), cell_i, k]
				mmi.multimesh = mm
				if wind_shader != null and float(sp.get("wind_amp", 0.0)) > 0.0:
					mmi.material_override = p["mat"]
				mmi.visibility_range_begin = begin
				mmi.visibility_range_end = end
				mmi.visibility_range_begin_margin = 4.0 if k > 0 else 0.0
				mmi.visibility_range_end_margin = 4.0
				mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if (k == 0 and shadows) else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				mmi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
				add_child(mmi)
		if imp_mesh != null:
			var bmm := MultiMesh.new()
			bmm.transform_format = MultiMesh.TRANSFORM_3D
			bmm.mesh = imp_mesh
			bmm.instance_count = n
			bmm.buffer = buf
			var bmi := MultiMeshInstance3D.new()
			bmi.name = "%s_c%d_far" % [sp.get("id", model), cell_i]
			bmi.multimesh = bmm
			bmi.visibility_range_begin = float(ranges[2])
			bmi.visibility_range_begin_margin = 4.0
			bmi.visibility_range_end = float(ranges[2]) * float(imp.get("end_factor", 2.2))
			bmi.visibility_range_end_margin = 8.0
			bmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			bmi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
			add_child(bmi)
		cell_i += 1
	if cd != null and cpos.size() > 0:
		var grid := {}
		for i in cpos.size():
			var key := Vector2i(floori(cpos[i].x / COL_CELL), floori(cpos[i].z / COL_CELL))
			var lst: Array = grid.get(key, [])
			lst.append(i)
			grid[key] = lst
		_col.append({"r": float(cd["radius_m"]), "h": float(cd["height_m"]), "pos": cpos, "sc": cscl, "grid": grid})

func _find_target() -> Node3D:
	if target != null and is_instance_valid(target):
		return target
	var t := get_tree().get_first_node_in_group("player") as Node3D
	if t == null:
		t = get_tree().root.find_child("Player", true, false) as Node3D
	if t == null:
		t = get_viewport().get_camera_3d()
	return t

func _process(delta: float) -> void:
	if _col.is_empty():
		return
	_acc += delta
	if _acc < 0.2:
		return
	_acc = 0.0
	var t := _find_target()
	if t != null:
		_update_colliders(to_local(t.global_position))

func _update_colliders(p: Vector3) -> void:
	var need := {}
	var cx0 := floori((p.x - COL_RADIUS) / COL_CELL)
	var cx1 := floori((p.x + COL_RADIUS) / COL_CELL)
	var cz0 := floori((p.z - COL_RADIUS) / COL_CELL)
	var cz1 := floori((p.z + COL_RADIUS) / COL_CELL)
	for si in _col.size():
		var s: Dictionary = _col[si]
		var grid: Dictionary = s["grid"]
		var pos: PackedVector3Array = s["pos"]
		for cx in range(cx0, cx1 + 1):
			for cz in range(cz0, cz1 + 1):
				var lst = grid.get(Vector2i(cx, cz))
				if lst == null:
					continue
				for i in lst:
					var q: Vector3 = pos[i]
					var dx := q.x - p.x
					var dz := q.z - p.z
					if dx * dx + dz * dz > COL_RADIUS * COL_RADIUS:
						continue
					var key: int = si * 10000000 + int(i)
					need[key] = true
					if not _active.has(key):
						_active[key] = _make_body(s, int(i))
	for key in _active.keys():
		if need.has(key):
			continue
		var b: StaticBody3D = _active[key]
		if Vector2(b.position.x - p.x, b.position.z - p.z).length() > COL_FREE:
			b.queue_free()
			_active.erase(key)

func _make_body(s: Dictionary, i: int) -> StaticBody3D:
	var sc: float = s["sc"][i]
	var shape := CylinderShape3D.new()
	shape.radius = float(s["r"]) * sc
	shape.height = float(s["h"]) * sc
	var cs := CollisionShape3D.new()
	cs.shape = shape
	cs.position = Vector3(0.0, shape.height * 0.5, 0.0)
	var body := StaticBody3D.new()
	body.add_child(cs)
	body.position = s["pos"][i]
	add_child(body)
	return body
'''
