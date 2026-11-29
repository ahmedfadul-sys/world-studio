"""إضاءة وبيئة مشروع Godot 4.7: سماء HDRI، شمس متطابقة مع السماء، Tonemap، وأوضاع جودة تناسب أجهزة 4 جيجا.

الناتج نصوص جاهزة (ext_resource / sub_resource / عقد) تُدرج في ملف المرحلة `.tscn`، و`project.godot` كامل،
وكاميرا طيران تجريبية، فيفتح المستخدم المجلد في Godot ويشغّل مباشرة.
"""
from __future__ import annotations

import math
from typing import Optional

ROOT = "World_Game"

# أوضاع الجودة: renderer (طريقة الرسم)، ظلال الشمس، تأثيرات الشاشة. «منخفض» = Compatibility (أخف ما يعمل على أقدم الأجهزة).
QUALITY = {
    "low":    dict(renderer="gl_compatibility", feature="GL Compatibility", shadow_mode=0, shadow_dist=140.0, shadow_size=2048, soft=1, msaa=0, ssao=False, glow=False, fog=False, hdri_res="1k"),
    "medium": dict(renderer="mobile",           feature="Mobile",           shadow_mode=1, shadow_dist=220.0, shadow_size=2048, soft=2, msaa=1, ssao=False, glow=False, fog=True,  hdri_res="1k"),
    "high":   dict(renderer="forward_plus",     feature="Forward Plus",     shadow_mode=2, shadow_dist=400.0, shadow_size=4096, soft=3, msaa=2, ssao=True,  glow=True,  fog=True,  hdri_res="2k"),
}


def quality_profile(q: str) -> dict:
    return QUALITY.get(q, QUALITY["medium"])


def sun_rows(az_deg: float, el_deg: float) -> tuple:
    """أساس Basis للضوء الاتجاهي (صفوف Transform3D في tscn). الضوء يسطع على محور -Z المحلي، فنجعل Z المحلي = اتجاه الشمس (نحو السماء).
    السمت من الشمال شرقاً (0=شمال=-Z، 90=شرق=+X). الأعمدة (X,Y,Z) محاور؛ الصف i = (X[i], Y[i], Z[i])."""
    az, el = math.radians(az_deg), math.radians(max(0.0, min(90.0, el_deg)))
    s = (math.sin(az) * math.cos(el), math.sin(el), -math.cos(az) * math.cos(el))
    up = (0.0, 1.0, 0.0)
    if abs(s[1]) > 0.9999:
        up = (0.0, 0.0, -1.0)
    x = (up[1] * s[2] - up[2] * s[1], up[2] * s[0] - up[0] * s[2], up[0] * s[1] - up[1] * s[0])
    n = math.sqrt(sum(c * c for c in x)) or 1.0
    x = tuple(c / n for c in x)
    y = (s[1] * x[2] - s[2] * x[1], s[2] * x[0] - s[0] * x[2], s[0] * x[1] - s[1] * x[0])
    return tuple(r for i in range(3) for r in (x[i], y[i], s[i]))


def lighting_for(project, hdri_mod=None) -> dict:
    """يحسم إعدادات الإضاءة النهائية: السماء (إن وُجدت منزّلة)، اتجاه الشمس وقوتها ولونها، التعريض. لا يُنزّل شيئاً من الإنترنت."""
    L, A = project.lighting, project.atmosphere
    prof = quality_profile(L.quality)
    out = dict(quality=L.quality, prof=prof, hdri=None, file=None, az=A.sun_azimuth, el=A.sun_elevation, has_sun=True,
               color=(1.0, 0.96, 0.88), energy=L.sun_energy, ev=L.exposure, rot=L.hdri_rotation_deg, sky_energy=L.sky_energy, ambient=L.ambient_energy)
    if L.hdri and hdri_mod is not None:
        rec = hdri_mod.record(L.hdri, prof["hdri_res"]) or hdri_mod.record(L.hdri, "1k")
        if rec:
            out.update(hdri=rec, file=hdri_mod.pack_dir(rec["id"], rec["resolution"]) / rec["file"])
            if L.sun_from_hdri:
                # دوران السماء حول Y بـ +θ يُنقص السمت (شرق → شمال)
                out.update(az=(rec["sun_azimuth"] - L.hdri_rotation_deg) % 360.0, el=rec["sun_elevation"], has_sun=bool(rec["has_sun"]),
                           color=tuple(0.5 * c + 0.5 for c in rec["sun_color"]))
                if not rec["has_sun"]:
                    out["energy"] = L.sun_energy * 0.35         # سماء غائمة: ضوء مباشر ضعيف وظل خفيف
    return out


def _col(c) -> str:
    return f"Color({c[0]:.3f}, {c[1]:.3f}, {c[2]:.3f}, 1)"


def scene_parts(lt: dict, size_max_m: float) -> dict:
    """نصوص tscn: ext_resources للسماء، sub_resources للبيئة، وخصائص عقدة الشمس."""
    prof = lt["prof"]
    ext, sub = [], []
    if lt["file"] is not None:
        ext.append(f'[ext_resource type="Texture2D" path="res://{ROOT}/sky/{lt["file"].name}" id="sky_hdr"]')
        sub.append(f'[sub_resource type="PanoramaSkyMaterial" id="sky_mat"]\npanorama = ExtResource("sky_hdr")\nfilter = true\nenergy_multiplier = {lt["sky_energy"]:.3f}\n')
    else:
        sub.append('[sub_resource type="ProceduralSkyMaterial" id="sky_mat"]\n')
    sub.append('[sub_resource type="Sky" id="sky"]\nsky_material = SubResource("sky_mat")\n')
    env = ['[sub_resource type="Environment" id="env"]', "background_mode = 2", 'sky = SubResource("sky")',
           "ambient_light_source = 3", f"ambient_light_energy = {lt['ambient']:.3f}", "reflected_light_source = 2",
           "tonemap_mode = 4", f"tonemap_exposure = {2 ** lt['ev']:.4f}"]
    if lt["file"] is not None and abs(lt["rot"]) > 1e-6:
        env.append(f"sky_rotation = Vector3(0, {math.radians(lt['rot']):.5f}, 0)")
    if prof["fog"]:
        dens = max(0.00005, min(0.0015, 1.5 / max(size_max_m, 1000.0)))
        env += ["fog_enabled = true", "fog_light_color = Color(0.62, 0.70, 0.78, 1)", f"fog_density = {dens:.6f}", "fog_sky_affect = 0.15", "fog_aerial_perspective = 0.25"]
    if prof["ssao"]:
        env.append("ssao_enabled = true")
    if prof["glow"]:
        env += ["glow_enabled = true", "glow_intensity = 0.5"]
    sub.append("\n".join(env) + "\n")
    rows = ", ".join(f"{v:.5f}" for v in sun_rows(lt["az"], lt["el"]))
    shadows = bool(lt["has_sun"] and lt["el"] > 2.0)
    sun = [f"transform = Transform3D({rows}, 0, 0, 0)", f"light_color = {_col(lt['color'])}", f"light_energy = {lt['energy']:.3f}"]
    if shadows:
        sun += ["shadow_enabled = true", f"directional_shadow_mode = {prof['shadow_mode']}", f"directional_shadow_max_distance = {prof['shadow_dist']:.1f}"]
    return {"ext": "\n".join(ext), "sub": "\n".join(sub), "sun": "\n".join(sun), "n": len(ext) + len(sub)}


def project_godot(quality: str, main_scene: str, name: str = "TerrainForge World") -> str:
    p = quality_profile(quality)
    return f'''; Engine configuration file — generated by TerrainForge (quality: {quality})
config_version=5

[application]

config/name="{name}"
run/main_scene="{main_scene}"
config/features=PackedStringArray("4.7", "{p['feature']}")

[display]

window/size/viewport_width=1280
window/size/viewport_height=720

[rendering]

renderer/rendering_method="{p['renderer']}"
renderer/rendering_method.mobile="{p['renderer'] if p['renderer'] != 'forward_plus' else 'mobile'}"
anti_aliasing/quality/msaa_3d={p['msaa']}
lights_and_shadows/directional_shadow/size={p['shadow_size']}
lights_and_shadows/directional_shadow/soft_shadow_filter_quality={p['soft']}
textures/vram_compression/import_etc2_astc=true
textures/default_filters/anisotropic_filtering_level=2
'''


FLY_GD = '''extends Camera3D
## كاميرا طيران للمعاينة: زر الفأرة الأيمن للنظر، WASD للحركة، Q/E نزولاً/صعوداً، Shift أسرع، العجلة تغيّر السرعة.
@export var speed := 60.0
@export var fast_mult := 6.0
@export var sensitivity := 0.003
var _yaw := 0.0
var _pitch := 0.0

func _ready() -> void:
	_yaw = rotation.y
	_pitch = rotation.x

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_RIGHT:
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if event.pressed else Input.MOUSE_MODE_VISIBLE
		elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_UP:
			speed *= 1.25
		elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			speed /= 1.25
	elif event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		_yaw -= event.relative.x * sensitivity
		_pitch = clampf(_pitch - event.relative.y * sensitivity, -1.5, 1.5)
		rotation = Vector3(_pitch, _yaw, 0.0)

func _process(delta: float) -> void:
	var d := Vector3.ZERO
	if Input.is_key_pressed(KEY_W): d -= global_transform.basis.z
	if Input.is_key_pressed(KEY_S): d += global_transform.basis.z
	if Input.is_key_pressed(KEY_A): d -= global_transform.basis.x
	if Input.is_key_pressed(KEY_D): d += global_transform.basis.x
	if Input.is_key_pressed(KEY_E): d += Vector3.UP
	if Input.is_key_pressed(KEY_Q): d -= Vector3.UP
	if d != Vector3.ZERO:
		var k := fast_mult if Input.is_key_pressed(KEY_SHIFT) else 1.0
		global_position += d.normalized() * speed * k * delta
'''
