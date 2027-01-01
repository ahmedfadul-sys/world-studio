"""32 تقنية لجعل العالم يبدو واقعياً، وما يُطبَّق منها تلقائياً في تصدير Godot حسب وضع الجودة.

المصدر: وثائق Godot 4 (Environment / CameraAttributes / Light3D / Viewport) وشروحات الإضاءة والتحرير الشائعة.
الحالة: applied = يُطبَّق في هذا الإصدار · earlier = طُبِّق سابقاً في TerrainForge · asset = يعتمد على أصول/رسم المستخدم · n/a = غير مدعوم في Godot.
"""
from __future__ import annotations

from typing import Dict, List

# (الرقم، الاسم العربي، المصطلح، الحالة، أين/ملاحظة)
CATALOG: List[tuple] = [
    (1, "ظلال ناعمة", "Soft shadows (PCSS)", "applied", "Sun.light_angular_distance + shadow_blur + فلتر ظلال ناعم"),
    (2, "إضاءة عالمية", "Global Illumination (SDFGI)", "applied", "Environment.sdfgi_* (جودة عالية، Forward+)"),
    (3, "إضاءة غير مباشرة على الشاشة", "SSIL", "applied", "Environment.ssil_* (عالية)"),
    (4, "انسداد محيطي", "SSAO", "applied", "Environment.ssao_* مضبوطة (عالية)"),
    (5, "انعكاسات الشاشة", "SSR", "applied", "Environment.ssr_* (عالية)"),
    (6, "ضباب حجمي وأشعة الشمس", "Volumetric fog / God rays", "applied", "Environment.volumetric_fog_* + Sun.light_volumetric_fog_energy (عالية)"),
    (7, "منظور جوي", "Aerial perspective", "earlier", "fog_aerial_perspective"),
    (8, "تبعثر الضوء نحو الشمس", "Fog sun scatter", "applied", "Environment.fog_sun_scatter"),
    (9, "تحويل ألوان سينمائي", "Tonemapping (AgX/ACES)", "earlier", "tonemap_mode + ضبط tonemap_white"),
    (10, "تعريض تلقائي", "Auto exposure", "applied", "CameraAttributesPractical (عالية، Forward+)"),
    (11, "توهج", "Bloom / Glow", "applied", "Environment.glow_* مضبوط (متوسطة وعالية)"),
    (12, "تصحيح الألوان", "Color grading / Adjustments", "applied", "Environment.adjustment_* (تباين/تشبع خفيف)"),
    (13, "عمق الميدان", "Depth of field", "n/a", "متوقف عمداً: يضر بوضوح اللعب؛ متاح في CameraAttributes لمن يريده"),
    (14, "مضاد تعرّج زمني", "TAA", "applied", "Viewport.use_taa (عالية) — tools/realism.gd"),
    (15, "MSAA", "Multisample AA", "earlier", "project.godot حسب الجودة"),
    (16, "إزالة الحزوز اللونية", "Debanding", "applied", "Viewport.use_debanding"),
    (17, "تصفية مائلة 16x", "Anisotropic filtering", "applied", "Viewport.anisotropic_filtering_level"),
    (18, "ظلال مقسّمة متدرجة", "PSSM cascades + blend", "applied", "directional_shadow_blend_splits + fade"),
    (19, "دقة خريطة الظل", "Shadow atlas size", "applied", "RenderingServer.directional_shadow_atlas_set_size"),
    (20, "انحياز الظل", "Shadow bias / normal bias", "applied", "Sun.shadow_bias / shadow_normal_bias"),
    (21, "سماء HDRI وإضاءة IBL", "HDRI / IBL", "earlier", "Poly Haven HDRI + الأجواء"),
    (22, "خامات PBR", "PBR (albedo/normal/roughness)", "earlier", "Poly Haven + tf_terrain.gdshader"),
    (23, "كسر التبليط", "Anti-tiling", "earlier", "في شادر التضاريس"),
    (24, "مزج بالارتفاع وإسقاط ثلاثي", "Height blend / triplanar", "earlier", "في شادر التضاريس"),
    (25, "بلل وثلج", "Wetness / snow", "earlier", "weather"),
    (26, "ماء بعمق وانكسار ورغوة", "Water shader", "earlier", "water_setup.gd"),
    (27, "رياح النباتات", "Vegetation wind", "earlier", "wind"),
    (28, "مستويات تفاصيل ولوحات بديلة", "LOD + impostors", "earlier", "meshoptimizer + scatter"),
    (29, "إخفاء ما لا يُرى", "Occlusion culling", "applied", "Viewport.use_occlusion_culling (يحتاج Occluders في لعبتك)"),
    (30, "دورة نهار/ليل وطقس", "Day-night / weather", "earlier", "moods + weather"),
    (31, "أصوات بيئية", "Ambient audio", "earlier", "procedural nature sounds"),
    (32, "تتبع الأشعة", "Ray tracing", "n/a", "غير مدعوم في Godot؛ SDFGI + SSR أقرب بديل"),
]


def _dedupe(lines: List[str]) -> List[str]:
    """آخر قيمة لكل خاصية تفوز (الأجواء تُدرج بعد الواقعية فتغلبها)، وتبقى الأسطر الحرة كما هي."""
    out: Dict[str, str] = {}
    free: List[str] = []
    for ln in lines:
        if " = " in ln:
            out[ln.split(" = ", 1)[0]] = ln
        else:
            free.append(ln)
    return free + list(out.values())


def env_lines(quality: str, size_max_m: float) -> List[str]:
    """خصائص Environment الإضافية. low = تعديلات ألوان فقط (Compatibility)."""
    e = ["adjustment_enabled = true", "adjustment_contrast = 1.06", "adjustment_saturation = 1.08",
         "fog_sun_scatter = 0.15"]
    if quality in ("medium", "high"):
        e += ["glow_enabled = true", "glow_intensity = 0.55", "glow_strength = 0.9", "glow_bloom = 0.04", "glow_hdr_threshold = 1.15",
              "glow_hdr_scale = 2.0", "glow_blend_mode = 2"]
    if quality == "high":
        cell = max(0.5, min(2.0, size_max_m / 2000.0))
        e += ["ssao_enabled = true", "ssao_radius = 2.0", "ssao_intensity = 2.2", "ssao_power = 1.6", "ssao_detail = 0.6", "ssao_light_affect = 0.15",
              "ssil_enabled = true", "ssil_radius = 5.0", "ssil_intensity = 0.9",
              "ssr_enabled = true", "ssr_max_steps = 64", "ssr_fade_in = 0.15", "ssr_fade_out = 2.0", "ssr_depth_tolerance = 0.2",
              "sdfgi_enabled = true", "sdfgi_use_occlusion = true", "sdfgi_cascades = 4", f"sdfgi_min_cell_size = {cell:.3f}", "sdfgi_read_sky_light = true",
              "sdfgi_bounce_feedback = 0.5", "sdfgi_energy = 1.0",
              "volumetric_fog_enabled = true", "volumetric_fog_density = 0.008", "volumetric_fog_anisotropy = 0.6", "volumetric_fog_length = 120.0",
              "volumetric_fog_sky_affect = 0.3", "volumetric_fog_gi_inject = 1.0"]
    return e


def merge_env(base: List[str], quality: str, size_max_m: float, override: List[str] | None = None) -> List[str]:
    return _dedupe(base + env_lines(quality, size_max_m) + (override or []))


def sun_lines(quality: str) -> List[str]:
    s = ["directional_shadow_blend_splits = true", "directional_shadow_fade_start = 0.85", "shadow_bias = 0.04", "shadow_normal_bias = 1.4"]
    if quality in ("medium", "high"):
        s += ["shadow_blur = 1.2"]
    if quality == "high":
        s += ["light_angular_distance = 0.5", "light_volumetric_fog_energy = 1.0"]
    return s


def camera_sub(quality: str) -> str | None:
    """CameraAttributesPractical: التعريض التلقائي (Forward+ فقط)."""
    if quality != "high":
        return None
    return '[sub_resource type="CameraAttributesPractical" id="cam"]\nauto_exposure_enabled = true\nauto_exposure_speed = 0.6\nauto_exposure_scale = 0.4\n'


def realism_gd(quality: str) -> str:
    hi, mid = quality == "high", quality in ("medium", "high")
    return f'''extends Node
## واقعية إضافية تُطبَّق على الـ Viewport عند تشغيل المرحلة (جودة: {quality}). تُستدعى تلقائياً من level.gd.
## كل سطر اختياري: احذفه أو علّقه إن أردت إيقاف تقنية بعينها.
func setup(level: Node) -> void:
	var vp := level.get_viewport()
	if vp == null:
		return
	vp.set("anisotropic_filtering_level", 4)          # تصفية مائلة 16x للخامات على الأرض المائلة
	vp.set("use_debanding", true)                     # يزيل حزوز الألوان في السماء والضباب
	vp.set("use_occlusion_culling", true)             # يعمل مع عقد OccluderInstance3D في لعبتك
	vp.set("use_taa", {str(hi).lower()})                        # مضاد تعرّج زمني (Forward+)
	RenderingServer.directional_soft_shadow_filter_set_quality({"RenderingServer.SHADOW_QUALITY_SOFT_HIGH" if hi else ("RenderingServer.SHADOW_QUALITY_SOFT_MEDIUM" if mid else "RenderingServer.SHADOW_QUALITY_SOFT_LOW")})
	RenderingServer.positional_soft_shadow_filter_set_quality({"RenderingServer.SHADOW_QUALITY_SOFT_HIGH" if hi else ("RenderingServer.SHADOW_QUALITY_SOFT_MEDIUM" if mid else "RenderingServer.SHADOW_QUALITY_SOFT_LOW")})
	RenderingServer.directional_shadow_atlas_set_size({4096 if hi else 2048}, true)
'''


HOOK_GD = '''	# واقعية إضافية: ظلال ناعمة، تصفية مائلة، TAA، إزالة الحزوز (tools/realism.gd).
	var real_path := base.get_base_dir() + "/tools/realism.gd"
	if ResourceLoader.exists(real_path):
		var rz := Node.new()
		rz.name = "Realism"
		rz.set_script(load(real_path))
		add_child(rz)
		rz.call("setup", self)
'''


def report(quality: str) -> dict:
    return {"quality": quality, "terms": [{"n": n, "ar": ar, "term": term, "status": st, "where": w} for n, ar, term, st, w in CATALOG]}
