"""الرياح للتصدير: إعدادات JSON + شادر اهتزاز Godot + سكربت جسيمات (غبار/أوراق) تلتصق باللاعب.

المعادلة مطابقة حرفياً لما في المعاينة (frontend/src/scatterView.ts):
  s = strength·(0.55 + 0.45·sin(t+φ)) + gust·0.8·max(0, sin(0.37t + 0.2φ)) + 0.12·strength·sin(2.3t + 1.7φ)،  φ = 0.13·x + 0.11·z (موضع النسخة)
  الإزاحة (عالمية) = dir · h² · ref · amp · s،  h = y/ref  (y ارتفاع الرأس في فضاء الموديل)
الاتجاه: شرق = sin(a)، شمال = cos(a)، وفي Godot z = −شمال.
"""
from __future__ import annotations
import json, math
from typing import Dict

# (ارتفاع مرجعي م، معامل الاهتزاز) لكل نوع — الأشجار تتمايل قليلاً والأعشاب كثيراً
KIND = {"tree": (10.0, 0.05), "bush": (1.5, 0.12), "grass": (0.6, 0.35), "rock": (1.0, 0.0), "prop": (1.0, 0.0)}


def direction(deg: float):
    a = math.radians(deg)
    return math.sin(a), math.cos(a)           # (شرق، شمال)


def settings(project) -> dict:
    w = project.wind
    e, n = direction(w.direction_deg)
    return {"format": "terrainforge-wind", "version": 1, **w.model_dump(), "dir_east": round(e, 5), "dir_north": round(n, 5),
            "godot_dir_xz": [round(e, 5), round(-n, 5)], "kinds": {k: {"ref_height_m": v[0], "amp": v[1]} for k, v in KIND.items()}}


def shader(project) -> str:
    w = project.wind
    e, n = direction(w.direction_deg)
    on = 1.0 if w.enabled else 0.0
    return f'''// TerrainForge wind sway — Godot 4.x. يُستعمل كـ ShaderMaterial للأشجار/الشجيرات/الأعشاب (MultiMesh أو مفردة).
// انسخ albedo_tex من خامة الموديل؛ واضبط ref_height وsway_amp حسب النوع (شجرة: 10 / 0.05، شجيرة: 1.5 / 0.12، عشب: 0.6 / 0.35).
shader_type spatial;
render_mode cull_disabled;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform vec4 albedo_color : source_color = vec4(1.0);
uniform float roughness : hint_range(0.0, 1.0) = 0.9;
uniform float alpha_scissor : hint_range(0.0, 1.0) = 0.5;
uniform vec2 wind_dir = vec2({e:.5f}, {-n:.5f});            // (x شرق، z = −شمال)
uniform float wind_strength : hint_range(0.0, 1.0) = {w.strength * on:.3f};
uniform float wind_gust : hint_range(0.0, 1.0) = {w.gust * on:.3f};
uniform float wind_speed = {w.speed:.3f};
uniform float ref_height = 10.0;
uniform float sway_amp = 0.05;

void vertex() {{
	vec3 ip = MODEL_MATRIX[3].xyz;
	float h = max(VERTEX.y, 0.0) / ref_height;
	float ph = ip.x * 0.13 + ip.z * 0.11;
	float t = TIME * wind_speed;
	float s = wind_strength * (0.55 + 0.45 * sin(t + ph)) + wind_gust * 0.8 * max(0.0, sin(t * 0.37 + ph * 0.2)) + 0.12 * wind_strength * sin(t * 2.3 + ph * 1.7);
	vec3 d = vec3(wind_dir.x, 0.0, wind_dir.y) * h * h * ref_height * sway_amp * s;
	mat3 R = mat3(MODEL_MATRIX);
	float sc2 = dot(R[0], R[0]);
	VERTEX += (transpose(R) * d) / sc2;
}}

void fragment() {{
	vec4 c = texture(albedo_tex, UV) * albedo_color;
	ALBEDO = c.rgb;
	ROUGHNESS = roughness;
	ALPHA = c.a;
	ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
}}
'''


def particles_gd(project) -> str:
    w = project.wind
    e, n = direction(w.direction_deg)
    on = w.enabled
    return f'''extends Node3D
# غبار وأوراق متساقطة تتبع اللاعب (أو الكاميرا). أضف هذه العقدة إلى مشهدك وحدّد target = اللاعب. الأعداد صغيرة عمداً لأجهزة 4 جيجا.
@export var target: Node3D
@export var box_m := Vector3(50.0, 18.0, 50.0)
@export var leaves_amount := {w.leaves_amount if on and w.leaves else 0}
@export var dust_amount := {w.dust_amount if on and w.dust else 0}
@export var wind_dir := Vector3({e:.5f}, 0.0, {-n:.5f})
@export var wind_strength := {w.strength:.3f}

var _leaves: GPUParticles3D
var _dust: GPUParticles3D

func _ready() -> void:
	_leaves = _make(leaves_amount, 0.14, Color(0.62, 0.42, 0.18), 7.0, -0.9, 1.0)
	_dust = _make(dust_amount, 0.05, Color(0.78, 0.72, 0.6, 0.35), 9.0, -0.02, 0.35)

func _make(amount: int, size: float, color: Color, life: float, fall: float, speed_mul: float) -> GPUParticles3D:
	var p := GPUParticles3D.new()
	p.amount = max(amount, 1)
	p.emitting = amount > 0
	p.lifetime = life
	p.local_coords = false
	p.visibility_aabb = AABB(-box_m, box_m * 2.0)
	var m := ParticleProcessMaterial.new()
	m.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	m.emission_box_extents = box_m * 0.5
	m.direction = wind_dir
	m.spread = 25.0
	var v := 0.6 + wind_strength * 5.0
	m.initial_velocity_min = v * 0.6 * speed_mul
	m.initial_velocity_max = v * 1.2 * speed_mul
	m.gravity = Vector3(0.0, fall, 0.0)
	m.turbulence_enabled = true
	m.turbulence_noise_strength = 0.6
	m.angular_velocity_min = -90.0
	m.angular_velocity_max = 90.0
	p.process_material = m
	var q := QuadMesh.new()
	q.size = Vector2(size, size)
	var sm := StandardMaterial3D.new()
	sm.albedo_color = color
	sm.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	sm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	sm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	sm.cull_mode = BaseMaterial3D.CULL_DISABLED
	q.material = sm
	p.draw_pass_1 = q
	add_child(p)
	return p

func _process(_dt: float) -> void:
	var t: Node3D = target
	if t == null:
		var cam := get_viewport().get_camera_3d()
		if cam == null:
			return
		t = cam
	global_position = t.global_position + Vector3(0.0, box_m.y * 0.4, 0.0)
'''


def files(project) -> Dict[str, str]:
    return {"wind/wind.json": json.dumps(settings(project), ensure_ascii=False, indent=1), "wind/wind_sway.gdshader": shader(project), "wind/wind_particles.gd": particles_gd(project)}
