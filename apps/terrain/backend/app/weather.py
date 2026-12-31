"""الطقس: مطر وثلج وعاصفة رملية. جسيمات تتبع الكاميرا + سطح مبلل (مطر) أو مغطّى بالثلج (ثلج).

يُصدَّر سكربت جاهز tools/weather_setup.gd (الأرقام مخبوزة فيه، فلا حاجة لقراءة ملفات وقت التشغيل) وشادر weather/snow_cover.gdshader،
ويُوصَل تلقائياً من level.gd كما يُوصَل الماء. الأعداد صغيرة عمداً لأجهزة 4 جيجا، وتقلّ مع الجودة. الاتجاه من الرياح الموجودة.
نفس الثوابت مستعملة في المعاينة (frontend/src/weatherFx.ts).
"""
from __future__ import annotations
import json, math
from typing import Dict

# أنماط جاهزة؛ المفتاح mood = نمط من moods.PRESETS يُطبَّق معها (سماء وضباب مناسبان)
PRESETS: Dict[str, dict] = {
    "light_rain": {"label": "مطر خفيف", "kind": "rain", "intensity": 0.35, "wet_ground": True, "snow_cover": 0.0, "mood": "rainy"},
    "heavy_rain": {"label": "مطر غزير وعاصفة", "kind": "rain", "intensity": 0.9, "wet_ground": True, "snow_cover": 0.0, "mood": "storm"},
    "snowfall": {"label": "تساقط ثلج", "kind": "snow", "intensity": 0.5, "wet_ground": False, "snow_cover": 0.55, "mood": "snowy"},
    "blizzard": {"label": "عاصفة ثلجية", "kind": "snow", "intensity": 1.0, "wet_ground": False, "snow_cover": 0.9, "mood": "snowy"},
    "sandstorm": {"label": "عاصفة رملية", "kind": "sand", "intensity": 0.9, "wet_ground": False, "snow_cover": 0.0, "mood": "sandstorm"},
}

BASE_AMOUNT = {"rain": 1500, "snow": 900, "sand": 700}
QUALITY_MULT = {"low": 0.35, "medium": 0.7, "high": 1.0}
# لكل نوع: (حجم الجسيم م، لون، سرعة السقوط م/ث، عمر ث)
LOOK = {"rain": (0.02, "#b9c8d8", 17.0, 1.3), "snow": (0.07, "#ffffff", 1.6, 9.0), "sand": (0.06, "#cfa968", 0.2, 3.5)}


def amount(kind: str, intensity: float, quality: str) -> int:
    return int(round(BASE_AMOUNT[kind] * (0.25 + 0.75 * intensity) * QUALITY_MULT.get(quality, 0.7)))


def settings(project) -> dict:
    w, wd = project.weather, project.wind
    a = math.radians(wd.direction_deg)
    return {"format": "terrainforge-weather", "version": 1, "kind": w.kind, "intensity": w.intensity, "wet_ground": w.wet_ground, "snow_cover": w.snow_cover,
            "amount": amount(w.kind, w.intensity, project.lighting.quality), "wind_dir_xz": [round(math.sin(a), 5), round(-math.cos(a), 5)],
            "wind_strength": wd.strength if wd.enabled else 0.1}


SNOW_SHADER = '''// TerrainForge snow cover — Godot 4.x. طبقة next_pass فوق خامة التضاريس: ثلج على الأسطح المائلة للأعلى فقط.
shader_type spatial;
render_mode depth_draw_never, cull_back;

uniform float cover : hint_range(0.0, 1.0) = 0.6;
uniform vec3 snow_color : source_color = vec3(0.93, 0.95, 1.0);
varying vec3 wn;
varying vec3 wp;

void vertex() {
	wn = normalize((MODEL_NORMAL_MATRIX * NORMAL));
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	VERTEX += NORMAL * 0.02;
}

void fragment() {
	float up = smoothstep(0.78 - 0.5 * cover, 0.95 - 0.5 * cover, wn.y);
	float breakup = 0.8 + 0.2 * sin(wp.x * 0.7) * sin(wp.z * 0.9);
	ALBEDO = snow_color;
	ROUGHNESS = 0.85;
	ALPHA = clamp(up * breakup * (0.35 + 0.65 * cover), 0.0, 1.0);
}
'''


def setup_gd(project) -> str:
    s = settings(project)
    size, col, fall, life = LOOK[s["kind"]]
    c = [int(col[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return f'''extends Node
## طقس TerrainForge: جسيمات تتبع الكاميرا + سطح مبلل (مطر) أو مغطّى بثلج (ثلج). يُوصَل تلقائياً من level.gd؛ لا إعداد يدوي.
## للتعطيل من الكود: weather_node.queue_free().
const KIND := "{s['kind']}"
const AMOUNT := {s['amount']}
const WIND_DIR := Vector2({s['wind_dir_xz'][0]:.5f}, {s['wind_dir_xz'][1]:.5f})
const WIND_STRENGTH := {s['wind_strength']:.3f}
const WET_GROUND := {str(bool(s['wet_ground'])).lower()}
const SNOW_COVER := {s['snow_cover']:.3f}
const INTENSITY := {s['intensity']:.3f}
const BOX := Vector3(46.0, 26.0, 46.0)

var _rig: Node3D

func setup(level: Node3D, root_dir: String) -> void:
	_rig = Node3D.new()
	_rig.name = "WeatherRig"
	level.add_child(_rig)
	_make_particles()
	_surfaces(level, root_dir)

func _make_particles() -> void:
	var p := GPUParticles3D.new()
	p.amount = max(AMOUNT, 1)
	p.lifetime = {life:.2f}
	p.local_coords = false
	p.visibility_aabb = AABB(-BOX, BOX * 2.0)
	var m := ParticleProcessMaterial.new()
	m.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	m.emission_box_extents = Vector3(BOX.x * 0.5, 1.0, BOX.z * 0.5)
	var drift := 0.3 + WIND_STRENGTH * (4.0 if KIND != "rain" else 2.5)
	if KIND == "sand":
		m.direction = Vector3(WIND_DIR.x, 0.05, WIND_DIR.y)
		m.initial_velocity_min = 6.0 + WIND_STRENGTH * 12.0
		m.initial_velocity_max = 10.0 + WIND_STRENGTH * 18.0
		m.gravity = Vector3(0.0, -{fall}, 0.0)
		m.emission_box_extents = Vector3(BOX.x * 0.5, BOX.y * 0.3, BOX.z * 0.5)
		m.turbulence_enabled = true
		m.turbulence_noise_strength = 1.2
	else:
		m.direction = Vector3(WIND_DIR.x * drift * 0.05, -1.0, WIND_DIR.y * drift * 0.05)
		m.spread = 3.0 if KIND == "rain" else 25.0
		m.initial_velocity_min = {fall:.2f} * 0.9
		m.initial_velocity_max = {fall:.2f} * 1.1
		m.gravity = Vector3(WIND_DIR.x * drift, 0.0, WIND_DIR.y * drift)
		if KIND == "snow":
			m.turbulence_enabled = true
			m.turbulence_noise_strength = 0.8
	p.process_material = m
	var q := QuadMesh.new()
	var sm := StandardMaterial3D.new()
	sm.albedo_color = Color({c[0]:.3f}, {c[1]:.3f}, {c[2]:.3f}, {0.55 if s['kind'] == 'rain' else 0.85 if s['kind'] == 'snow' else 0.3})
	sm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	sm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	sm.cull_mode = BaseMaterial3D.CULL_DISABLED
	if KIND == "rain":
		q.size = Vector2({size:.3f}, 0.55)
		sm.billboard_mode = BaseMaterial3D.BILLBOARD_FIXED_Y
	else:
		q.size = Vector2({size:.3f}, {size:.3f})
		sm.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	q.material = sm
	p.draw_pass_1 = q
	p.position = Vector3(0.0, 2.0 if KIND == "sand" else BOX.y * 0.5, 0.0)
	_rig.add_child(p)

func _surfaces(level: Node3D, root_dir: String) -> void:
	var snow: Material = null
	if SNOW_COVER > 0.0 and ResourceLoader.exists(root_dir + "/weather/snow_cover.gdshader"):
		var sh: Shader = load(root_dir + "/weather/snow_cover.gdshader")
		var smat := ShaderMaterial.new()
		smat.shader = sh
		smat.set_shader_parameter("cover", SNOW_COVER)
		snow = smat
	for n in level.find_children("Terrain*", "MeshInstance3D", true, false):
		var mi := n as MeshInstance3D
		if mi.mesh == null:
			continue
		for i in mi.mesh.get_surface_count():
			var ov := mi.get_surface_override_material(i)
			if ov is ShaderMaterial and ov.has_meta("tf_pbr"):
				# مادة PBR الخاصة بالتضاريس: بلل وثلج عبر باراميترات الشادر نفسه.
				if WET_GROUND:
					ov.set_shader_parameter("wet", INTENSITY)
				if SNOW_COVER > 0.0:
					ov.set_shader_parameter("snow", SNOW_COVER)
				continue
			var mat := mi.mesh.surface_get_material(i)
			if mat is BaseMaterial3D:
				var d := mat.duplicate() as BaseMaterial3D
				if WET_GROUND:
					d.roughness = d.roughness * (1.0 - 0.65 * INTENSITY)
					d.albedo_color = d.albedo_color * (1.0 - 0.35 * INTENSITY)
				if snow != null:
					d.next_pass = snow
				mi.set_surface_override_material(i, d)

func _process(_dt: float) -> void:
	var cam := get_viewport().get_camera_3d()
	if cam != null and _rig != null:
		_rig.global_position = cam.global_position
'''


def files(project) -> Dict[str, str]:
    w = project.weather
    if not w.enabled:
        return {}
    out = {"weather/weather.json": json.dumps(settings(project), ensure_ascii=False, indent=1), "tools/weather_setup.gd": setup_gd(project)}
    if w.kind == "snow" or w.snow_cover > 0:
        out["weather/snow_cover.gdshader"] = SNOW_SHADER
    return out
