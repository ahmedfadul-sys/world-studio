"""مظهر الماء في Godot والمعاينة (يستعمل إعدادات Water الموجودة): شادر Godot (كامل بعمق وانكسار ورغوة، وخفيف) + سكربت يطبّقه تلقائياً على أسطح TF_Water.

الأمواج: 4 موجات جيبية موجَّهة بالرياح، تُحسب منها «ميلان» السطح وتُحوَّل إلى Normal فقط (السطح مستوٍ، لا إزاحة رؤوس).
نفس الثوابت مستعملة في معاينة three.js (frontend/src/water.ts).
"""
from __future__ import annotations
import json
from typing import Dict

# ألوان (ضحل، عميق) ووضوح (م) وإعدادات لكل نمط
PRESETS = {      # أسماء الحقول = حقول schemas.Water (نفسها تُستعمل في Blender)
    "tropical": {"label": "بحر استوائي صافٍ", "shallow_color": "#3fb9b0", "deep_color": "#06406b", "absorption_depth_m": 7.0, "foam_amount": 0.7, "wave_height_m": 0.25, "wave_scale_m": 14.0, "roughness": 0.04},
    "sea": {"label": "بحر عميق", "shallow_color": "#2f7f8f", "deep_color": "#082a45", "absorption_depth_m": 4.0, "foam_amount": 1.0, "wave_height_m": 0.6, "wave_scale_m": 22.0, "roughness": 0.06},
    "lake": {"label": "بحيرة جبلية", "shallow_color": "#4c9c8e", "deep_color": "#0d3b4a", "absorption_depth_m": 5.0, "foam_amount": 0.3, "wave_height_m": 0.08, "wave_scale_m": 9.0, "roughness": 0.03},
    "river": {"label": "نهر عكر", "shallow_color": "#8a7a55", "deep_color": "#4d4430", "absorption_depth_m": 1.2, "foam_amount": 0.8, "wave_height_m": 0.12, "wave_scale_m": 6.0, "roughness": 0.08},
    "swamp": {"label": "مستنقع", "shallow_color": "#6b7a3a", "deep_color": "#2b3517", "absorption_depth_m": 0.8, "foam_amount": 0.1, "wave_height_m": 0.04, "wave_scale_m": 5.0, "roughness": 0.12},
}

# أمواج: (زاوية عن اتجاه الرياح rad، مضاعف التردد نسبةً إلى 2π/wave_scale_m، سعة نسبية من wave_height_m)
WAVES = [(0.0, 1.0, 0.50), (0.7, 1.9, 0.30), (-0.9, 3.4, 0.15), (1.9, 7.0, 0.08)]


def _wave_fn() -> str:
    rows = ",\n".join(f"\t\tvec3({a:.3f}, {f:.3f}, {amp:.3f})" for a, f, amp in WAVES)
    return f'''const vec3 WAVES[4] = vec3[4](
{rows}
);

// ميلان سطح الماء (d h / d x, d h / d z) عند موضع عالمي p (متر).
vec2 waves(vec2 p, float t) {{
	vec2 g = vec2(0.0);
	for (int i = 0; i < 4; i++) {{
		float ca = cos(WAVES[i].x), sa = sin(WAVES[i].x);
		vec2 d = vec2(wind_dir.x * ca - wind_dir.y * sa, wind_dir.x * sa + wind_dir.y * ca);
		float f = WAVES[i].y * 6.2832 / max(wave_scale_m, 0.5);
		float ph = dot(d, p) * f + t * sqrt(9.8 * f) * wave_speed;
		g += d * (WAVES[i].z * f * cos(ph));
	}}
	return g * wave_height_m * (0.3 + 0.7 * wind_strength);
}}
'''


_COMMON = '''uniform vec4 shallow_color : source_color = vec4(0.25, 0.72, 0.69, 1.0);
uniform vec4 deep_color : source_color = vec4(0.02, 0.25, 0.42, 1.0);
uniform float wave_height_m = 0.15;
uniform float wave_scale_m = 12.0;
uniform float wave_speed = 0.5;
uniform vec2 wind_dir = vec2(1.0, 0.0);
uniform float wind_strength = 0.5;
uniform float roughness = 0.05;
varying vec3 wpos;
'''


def shader(full: bool) -> str:
    head = "// TerrainForge water — Godot 4.x. يُطبَّق تلقائياً بواسطة tools/water_setup.gd على أسطح TF_Water.\nshader_type spatial;\nrender_mode cull_disabled, specular_schlick_ggx;\n\n"
    if full:
        body = _COMMON + '''uniform float absorption_depth_m = 6.0;
uniform float foam_amount = 1.0;
uniform float foam_width_m = 3.0;
uniform float refraction = 0.04;
uniform bool use_compat = false;
uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler2D screen_tex : hint_screen_texture, repeat_disable, filter_linear_mipmap;

''' + _wave_fn() + '''
float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 g = waves(wpos.xz, TIME);
	vec3 nw = normalize(vec3(-g.x, 1.0, -g.y));
	NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);

	float d = texture(depth_tex, SCREEN_UV).r;
	vec3 ndc = use_compat ? vec3(SCREEN_UV, d) * 2.0 - 1.0 : vec3(SCREEN_UV * 2.0 - 1.0, d);
	vec4 vp = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
	vp.xyz /= vp.w;
	float thick = max(VERTEX.z - vp.z, 0.0);            // سُمك عمود الماء بالمتر (z المنظور سالب)

	float k = 1.0 - exp(-thick / max(absorption_depth_m, 0.05));
	vec3 col = mix(shallow_color.rgb, deep_color.rgb, k);
	vec2 ruv = clamp(SCREEN_UV + NORMAL.xy * refraction * (1.0 - k), vec2(0.001), vec2(0.999));
	vec3 bg = textureLod(screen_tex, ruv, 0.0).rgb;

	float shore = 1.0 - smoothstep(0.0, foam_width_m, thick);
	float n1 = hash21(floor(wpos.xz * 3.0 + vec2(TIME * 0.4, 0.0)));
	float foam = clamp(shore * foam_amount * 0.6 * (0.55 + 0.9 * n1) * (0.6 + 0.4 * sin(TIME * 1.3 + wpos.x * 0.7 + wpos.z * 0.5)), 0.0, 1.0);

	ALBEDO = mix(col * k, vec3(0.95), foam);
	EMISSION = bg * (1.0 - k) * (1.0 - foam);
	ROUGHNESS = mix(roughness, 0.55, foam);
	SPECULAR = 0.55;
	METALLIC = 0.0;
	ALPHA = 1.0;
}
'''
    else:
        body = _COMMON + '''
''' + _wave_fn() + '''
void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 g = waves(wpos.xz, TIME);
	vec3 nw = normalize(vec3(-g.x, 1.0, -g.y));
	NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);
	ALBEDO = mix(shallow_color.rgb, deep_color.rgb, 0.65);
	ROUGHNESS = roughness;
	SPECULAR = 0.5;
	METALLIC = 0.0;
	ALPHA = 0.82;
}
'''
    return head + body


SETUP_GD = '''extends Node
## TerrainForge: يطبّق شادر الماء على أسطح TF_Water (البحر والبحيرات والأنهار) في المرحلة. يُستدعى من level.gd.
func setup(level: Node, root_dir: String) -> void:
	var cfg_path := root_dir + "/water/water.json"
	if not FileAccess.file_exists(cfg_path):
		return
	var cfg = JSON.parse_string(FileAccess.get_file_as_string(cfg_path))
	if typeof(cfg) != TYPE_DICTIONARY or not bool(cfg.get("enabled", true)):
		return
	var compat := RenderingServer.get_current_rendering_method() == "gl_compatibility"
	var lite := bool(cfg.get("lite", false))
	var spath := root_dir + "/water/" + ("tf_water_lite.gdshader" if lite else "tf_water.gdshader")
	if not ResourceLoader.exists(spath):
		push_warning("TerrainForge: شادر الماء غير موجود: " + spath)
		return
	var mat := ShaderMaterial.new()
	mat.shader = load(spath) as Shader
	var params: Dictionary = cfg.get("params", {})
	for key in params:
		var v = params[key]
		if typeof(v) == TYPE_STRING:
			mat.set_shader_parameter(key, Color(v))
		elif typeof(v) == TYPE_ARRAY and v.size() == 2:
			mat.set_shader_parameter(key, Vector2(float(v[0]), float(v[1])))
		else:
			mat.set_shader_parameter(key, v)
	if not lite:
		mat.set_shader_parameter("use_compat", compat)
	for n in level.find_children("*", "MeshInstance3D", true, false):
		var mi := n as MeshInstance3D
		if mi == null or mi.mesh == null:
			continue
		var water := str(mi.name) in ["Sea", "Lakes", "Rivers"]
		if not water and mi.mesh.get_surface_count() > 0:
			var m := mi.mesh.surface_get_material(0)
			water = m != null and m.resource_name == "TF_Water"
		if water:
			mi.material_override = mat
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
'''


def _hex(c: str) -> str:
    return c if isinstance(c, str) and c.startswith("#") else "#808080"


def settings(project) -> dict:
    w = project.water
    from . import wind as wind_mod
    e, n = wind_mod.direction(project.wind.direction_deg)
    wd = [round(e, 5), round(-n, 5)]                 # (x شرق، z = −شمال)
    return {"format": "terrainforge-water", "version": 1, "enabled": bool(w.enabled), "lite": project.lighting.quality == "low",
            "params": {"shallow_color": _hex(w.shallow_color), "deep_color": _hex(w.deep_color), "absorption_depth_m": w.absorption_depth_m, "foam_amount": w.foam_amount,
                       "foam_width_m": w.foam_width_m, "wave_height_m": w.wave_height_m, "wave_scale_m": w.wave_scale_m, "wave_speed": w.wave_speed,
                       "roughness": w.roughness, "refraction": round(max(0.0, (w.ior - 1.0)) * 0.12, 4),
                       "wind_dir": wd, "wind_strength": float(project.wind.strength if project.wind.enabled else 0.1)}}


def files(project) -> Dict[str, str]:
    return {"water/water.json": json.dumps(settings(project), ensure_ascii=False, indent=1),
            "water/tf_water.gdshader": shader(True), "water/tf_water_lite.gdshader": shader(False), "tools/water_setup.gd": SETUP_GD}
