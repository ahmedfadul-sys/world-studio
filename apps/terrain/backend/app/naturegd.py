"""سكربت Godot الذي يبني نثر المرحلة وقت التشغيل: MultiMesh لكل خلية ولكل مستوى LOD، وتبديل المستويات بمدى الرؤية، وربط شادر الرياح تلقائياً.

لا يتطلب أي إعداد يدوي: level.gd يُنشئ عقدة Nature ويستدعي build(). المسارات نسبية لمكان السكربت فيُدمج المجلد في أي مشروع.
"""

NATURE_GD = '''extends Node3D
## TerrainForge: يبني الأشجار والصخور والأعشاب (MultiMesh) من scatter/index.json.
## كل خلية = MultiMeshInstance3D لكل مستوى LOD؛ المدى بين begin/end يختار المستوى فلا يُرسم إلا ما حولك. الظل لـ LOD0 فقط.
## ملاحظة التصدير: أضف  *.tfs, *.json, *.gdshader  إلى «Filters to export non-resource files» في إعدادات التصدير.
const HEADER := 16
const STRIDE := 20   # 5 × float32: x, y(شمال), z(ارتفاع), yaw_rad, scale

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
	var cell_i := 0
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
		cell_i += 1
'''
