"""الأجواء: سماء إجرائية + غيوم تتبع الرياح + ضباب + وقت اليوم + أجواء جاهزة (واقعي، مظلم دائماً، بلون معيّن، عاصفة…).

مصدر واحد للحقيقة: resolve() تحسب القيم النهائية (اتجاه الشمس، ألوان السماء والضباب والغيوم، الطاقة…) ومنها يُبنى
مشهد Godot (tscn + شادر السماء) وتُرسم معاينة three.js (تجلبها الواجهة من /api/mood/resolve وشادر السماء من /api/mood/sky-glsl)،
فلا يوجد جدول ألوان مكرَّر بين الاثنين. لا يُنتج project.godot.
"""
from __future__ import annotations
import math
from typing import Dict, List, Tuple

Vec = Tuple[float, float, float]


def _hex(h: str) -> Vec:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]


def to_hex(c: Vec) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, v)) * 255):02x}" for v in c)


def _mix(a: Vec, b: Vec, t: float) -> Vec:
    return tuple(x + (y - x) * t for x, y in zip(a, b))  # type: ignore[return-value]


def _lum(c: Vec) -> float:
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _smooth(a: float, b: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


# أجواء جاهزة: تُطبَّق كقيم على حقول Mood ثم تُعدَّل يدوياً. المفاتيح = حقول schemas.Mood
PRESETS: Dict[str, dict] = {
    "realistic": {"label": "واقعي (نهار صافٍ)", "time_h": 14.0, "cloud_cover": 0.35, "cloud_speed": 1.0, "cloud_dark": 0.0, "fog_mult": 1.0, "haze": 0.3, "stars": 1.0, "light_mult": 1.0, "tint": "#ffffff", "tint_strength": 0.0},
    "golden": {"label": "غروب ذهبي", "time_h": 17.4, "cloud_cover": 0.45, "cloud_speed": 0.8, "cloud_dark": 0.0, "fog_mult": 1.3, "haze": 0.5, "stars": 1.0, "light_mult": 1.0, "tint": "#ffffff", "tint_strength": 0.0},
    "overcast": {"label": "غائم رمادي", "time_h": 13.0, "cloud_cover": 0.9, "cloud_speed": 1.2, "cloud_dark": 0.35, "fog_mult": 1.6, "haze": 0.6, "stars": 1.0, "light_mult": 0.7, "tint": "#ffffff", "tint_strength": 0.0},
    "storm": {"label": "عاصفة", "time_h": 15.0, "cloud_cover": 1.0, "cloud_speed": 2.2, "cloud_dark": 0.85, "fog_mult": 2.4, "haze": 0.7, "stars": 1.0, "light_mult": 0.45, "tint": "#5a6a80", "tint_strength": 0.35},
    "foggy_morning": {"label": "صباح ضبابي", "time_h": 6.8, "cloud_cover": 0.5, "cloud_speed": 0.5, "cloud_dark": 0.1, "fog_mult": 5.0, "haze": 0.8, "stars": 1.0, "light_mult": 0.85, "tint": "#cfd8e6", "tint_strength": 0.25},
    "desert": {"label": "صحراء حارّة", "time_h": 12.5, "cloud_cover": 0.08, "cloud_speed": 0.6, "cloud_dark": 0.0, "fog_mult": 0.7, "haze": 0.8, "stars": 1.0, "light_mult": 1.15, "tint": "#ffb668", "tint_strength": 0.4},
    "dark": {"label": "مظلم دائماً (ليل)", "time_h": 23.5, "cloud_cover": 0.35, "cloud_speed": 0.7, "cloud_dark": 0.2, "fog_mult": 2.0, "haze": 0.4, "stars": 1.0, "light_mult": 1.0, "tint": "#3a4a8a", "tint_strength": 0.15},
    "dusk": {"label": "شفق بنفسجي دائم", "time_h": 18.9, "cloud_cover": 0.55, "cloud_speed": 0.8, "cloud_dark": 0.3, "fog_mult": 2.2, "haze": 0.6, "stars": 1.0, "light_mult": 0.9, "tint": "#8a4fd0", "tint_strength": 0.45},
    "rainy": {"label": "ماطر رمادي", "time_h": 14.0, "cloud_cover": 0.95, "cloud_speed": 1.4, "cloud_dark": 0.55, "fog_mult": 2.2, "haze": 0.6, "stars": 1.0, "light_mult": 0.55, "tint": "#7f8fa3", "tint_strength": 0.3},
    "snowy": {"label": "ثلجي أبيض", "time_h": 13.0, "cloud_cover": 0.95, "cloud_speed": 0.9, "cloud_dark": 0.15, "fog_mult": 3.0, "haze": 0.8, "stars": 1.0, "light_mult": 0.85, "tint": "#dfe8f5", "tint_strength": 0.45},
    "sandstorm": {"label": "عاصفة رملية", "time_h": 13.0, "cloud_cover": 0.7, "cloud_speed": 2.5, "cloud_dark": 0.2, "fog_mult": 6.0, "haze": 0.95, "stars": 1.0, "light_mult": 0.7, "tint": "#c89a5a", "tint_strength": 0.65},
    "tinted": {"label": "بلون معيّن (اختر اللون)", "time_h": 14.0, "cloud_cover": 0.4, "cloud_speed": 1.0, "cloud_dark": 0.0, "fog_mult": 1.5, "haze": 0.5, "stars": 1.0, "light_mult": 1.0, "tint": "#d0603a", "tint_strength": 0.7},
}

# ألوان sRGB عند ارتفاع الشمس e (درجات): سماء الذروة، الأفق، لون الشمس، طاقتها (1 = الظهيرة)، المحيط، الضباب، النجوم
STOPS: List[Tuple[float, str, str, str, float, float, str, float]] = [
    (-18, "#02050f", "#0a1328", "#9fb4e0", 0.0, 0.20, "#0b1428", 1.00),
    (-6, "#08122e", "#26305a", "#9fb4e0", 0.0, 0.26, "#1b2548", 0.70),
    (-1, "#1a2a5c", "#d9693f", "#ff7a3a", 0.0, 0.42, "#8a5a58", 0.20),
    (3, "#2b4c8c", "#ff9a5c", "#ff8a3a", 0.25, 0.55, "#d89a7a", 0.0),
    (10, "#356db5", "#f5c79c", "#ffc08a", 0.60, 0.80, "#b9b6b0", 0.0),
    (30, "#2f7ad6", "#a8cdf0", "#fff0d6", 0.92, 1.00, "#9fb8d0", 0.0),
    (70, "#1f68c8", "#8fc0ee", "#fff6e8", 1.00, 1.10, "#9fb8d0", 0.0),
]
MOON_COLOR = "#8fa8e0"
MIN_AMBIENT = 0.22            # الأجواء الملوّنة والمظلمة تبقى مقروءة ولا تصير سواداً تاماً


def sun_angles(time_h: float) -> Tuple[float, float]:
    """ارتفاع الشمس (درجات، سالب = تحت الأفق) وسمتها (من الشمال مع عقارب الساعة): شروق 6 شرقاً، ظهر 12 جنوباً، غروب 18 غرباً."""
    a = (time_h - 6.0) / 12.0 * math.pi
    return 68.0 * math.sin(a), (90.0 + (time_h - 6.0) / 12.0 * 180.0) % 360.0


def _stops_at(e: float) -> dict:
    s = STOPS
    if e <= s[0][0]:
        r = s[0]; t = 0.0; lo = hi = r
    elif e >= s[-1][0]:
        lo = hi = s[-1]; t = 0.0
    else:
        i = max(k for k in range(len(s) - 1) if s[k][0] <= e)
        lo, hi = s[i], s[i + 1]; t = (e - lo[0]) / (hi[0] - lo[0])
    m = lambda j: _mix(_hex(lo[j]), _hex(hi[j]), t)
    f = lambda j: lo[j] + (hi[j] - lo[j]) * t
    return dict(zenith=m(1), horizon=m(2), sun_color=m(3), sun_energy=f(4), ambient=f(5), fog=m(6), stars=f(7))


def _tint(c: Vec, tint: Vec, k: float) -> Vec:
    """يميل باللون إلى tint مع حفظ سطوعه الأصلي تقريباً (فلا يضيء الليل ولا يُعتّم النهار)."""
    if k <= 0:
        return c
    t = tuple(v / max(_lum(tint), 0.08) for v in tint)
    base = max(_lum(c), 0.02)
    tc = tuple(v * base for v in t)
    mx = max(tc)
    if mx > 1.0:             # لا يمكن الوصول إلى هذا السطوع بهذا اللون الصرف: نخفّف التشبّع بدل القصّ فيبقى السطوع كما هو
        s = max(0.0, (1.0 - base) / (mx - base))
        tc = tuple(base + (v - base) * s for v in tc)
    return _mix(c, tc, k)  # type: ignore[return-value]


def resolve(mood, wind=None) -> dict:
    """القيم النهائية للجو من إعدادات Mood: تُستعمل في Godot والمعاينة معاً."""
    e, az = sun_angles(mood.time_h)
    st = _stops_at(e)
    k = mood.tint_strength
    tint = _hex(mood.tint)
    zenith, horizon = _tint(st["zenith"], tint, k), _tint(st["horizon"], tint, k)
    fog = _tint(st["fog"], tint, k)
    sun_color = _tint(st["sun_color"], tint, k * 0.6)
    sun_e = st["sun_energy"]
    # القمر يضيء بعد غروب الشمس تماماً
    moon_e = 0.30 if e < -3.0 else 0.0
    if e < -3.0:
        light_az, light_el = (az + 180.0) % 360.0, 38.0
        light_color, light_energy = _tint(_hex(MOON_COLOR), tint, k * 0.5), moon_e
    else:
        light_az, light_el = az, max(e, 2.5)
        light_color, light_energy = sun_color, max(sun_e, 0.30)          # وهج الشفق: لا فجوة مظلمة بين الشمس والقمر
    light_energy *= mood.light_mult
    cover = mood.cloud_cover
    # الغيوم: لون مضيء من لون الشمس/الأفق ولون ظل يميل إلى الأسود الأزرق، وتغمق مع cloud_dark
    day = _smooth(-6.0, 8.0, e)
    lit = _mix(_mix((1.0, 1.0, 1.0), horizon, 0.25), sun_color, 0.35 if e > -2 else 0.05)
    lit = tuple(v * (0.10 + 0.90 * day) for v in lit)
    shade = _mix((0.52, 0.56, 0.64), tuple(v * 0.8 for v in zenith), 0.3)
    shade = tuple(v * (0.30 + 0.70 * day) for v in shade)
    dark = mood.cloud_dark
    storm = (0.16, 0.17, 0.20)
    lit, shade = _mix(lit, tuple(v * (0.15 + 0.85 * day) for v in storm), dark), _mix(shade, tuple(v * 0.5 * (0.2 + 0.8 * day) for v in storm), dark)
    ground = _mix(fog, (0.05, 0.05, 0.06), 0.3)
    amb_base = _mix(zenith, horizon, 0.5)
    need = max(0.0, min(1.0, (0.30 - _lum(amb_base)) / 0.30))      # ضوء محيط ملوَّن يرفع الليل إلى حدّ مقروء
    amb_col = _mix(amb_base, _tint((0.30, 0.37, 0.55), tint, k * 0.7), need * 0.85)
    ambient = max(MIN_AMBIENT, st["ambient"] * (0.6 + 0.4 * mood.light_mult)) * (1.0 - 0.35 * dark * day)
    wd = [0.0, 0.0]; ws = 0.5
    if wind is not None:
        a = math.radians(wind.direction_deg); wd = [math.sin(a), -math.cos(a)]; ws = wind.strength if wind.enabled else 0.1
    return {
        "elevation_deg": round(e, 3), "light_azimuth": round(light_az, 3), "light_elevation": round(light_el, 3),
        "light_color": to_hex(light_color), "light_energy": round(light_energy, 4), "is_moon": bool(e < -3.0),
        "day_factor": round(day, 4), "ambient_energy": round(ambient, 4), "ambient_color": to_hex(amb_col), "sun_dir": _dir(az, e), "sun_visible": 1.0 if e > -3.0 else 0.0, "sun_color": to_hex(sun_color),
        "zenith": to_hex(zenith), "horizon": to_hex(horizon), "ground": to_hex(ground), "fog_color": to_hex(fog),
        "cloud_lit": to_hex(lit), "cloud_shade": to_hex(shade), "cloud_cover": round(cover, 3), "cloud_speed": mood.cloud_speed,
        "stars": round(st["stars"] * mood.stars * (1.0 - 0.9 * cover), 3), "haze": mood.haze, "fog_mult": mood.fog_mult,
        "wind_dir": wd, "wind_strength": ws, "exposure_ev": round(0.7 * _smooth(0.0, -10.0, e) if e < 0 else 0.0, 3),
    }


def _dir(az: float, el: float) -> List[float]:
    a, e = math.radians(az), math.radians(el)
    return [round(math.cos(e) * math.sin(a), 5), round(math.sin(e), 5), round(-math.cos(e) * math.cos(a), 5)]


def fog_density(size_max_m: float, fog_mult: float) -> float:
    """كثافة الضباب لكل متر: تتناسب عكساً مع حجم العالم وتتضاعف بمضاعف الجو."""
    return max(0.00001, min(0.004, 0.3 / max(size_max_m, 800.0) * fog_mult))


# ── GLSL مشترك بين شادر سماء Godot ومعاينة three.js (نفس الدالة حرفياً) ──
SKY_FN = '''// سماء TerrainForge: تدرّج + نجوم + قرص الشمس + غيوم تنجرف مع اتجاه الرياح. d = اتجاه النظر (Y للأعلى).
float tf_hash(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float tf_noise(vec2 p) {
	vec2 i = floor(p), f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(tf_hash(i), tf_hash(i + vec2(1.0, 0.0)), f.x), mix(tf_hash(i + vec2(0.0, 1.0)), tf_hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

float tf_fbm(vec2 p, int oct) {
	float a = 0.5, s = 0.0;
	for (int i = 0; i < 5; i++) {
		if (i >= oct) break;
		s += a * tf_noise(p);
		p = p * 2.03 + vec2(17.3, 9.1);
		a *= 0.5;
	}
	return s;
}

vec3 tf_sky(vec3 d, float t, int oct) {
	float h = d.y;
	vec3 col = mix(horizon_col, zenith_col, pow(clamp(h, 0.0, 1.0), 0.5));
	col = mix(col, ground_col, smoothstep(0.0, 0.25, -h));
	// هالة الشمس عند الأفق
	float sd = max(dot(d, sun_dir), 0.0);
	col += sun_col * sun_vis * (pow(sd, 6.0) * 0.18 * haze + pow(sd, 90.0) * 0.35);
	// نجوم
	if (stars > 0.01 && h > 0.0) {
		vec2 sp = d.xz / (h + 0.25) * 90.0;
		vec2 id = floor(sp);
		float r = tf_hash(id);
		float tw = 0.65 + 0.35 * sin(t * (1.5 + 3.0 * tf_hash(id + 3.1)) + r * 40.0);
		float star = step(0.985, r) * (1.0 - smoothstep(0.0, 0.25, length(fract(sp) - 0.5))) * tw;
		col += vec3(star) * stars * smoothstep(0.02, 0.3, h);
	}
	// قرص الشمس
	col += sun_col * sun_vis * smoothstep(0.9993, 0.9998, dot(d, sun_dir)) * 4.0;
	// غيوم: مستوى وهمي؛ الانجراف مع الرياح (wind_dir يشير إلى وجهة الهبوب)
	if (cloud_cover > 0.01 && h > 0.01) {
		vec2 uv = d.xz / (h + 0.18) * 0.9;
		vec2 drift = wind_dir * t * cloud_speed * (0.012 + 0.05 * wind_strength);
		vec2 q = uv - drift;
		float n = tf_fbm(q * 1.3, oct);
		float dens = smoothstep(0.74 - cloud_cover * 0.55, 0.94 - cloud_cover * 0.55, n);
		vec2 toward = sun_dir.xz / max(length(sun_dir.xz), 0.001);
		float n2 = tf_fbm((q + toward * 0.09) * 1.3, oct);
		float lit = clamp(0.55 + (n - n2) * 5.0, 0.0, 1.0);
		vec3 cc = mix(cloud_shade, cloud_lit, lit);
		float fade = smoothstep(0.01, 0.22, h);
		col = mix(col, cc, dens * fade * 0.95);
	}
	return col;
}
'''

_UNI_GODOT = '''uniform vec3 zenith_col : source_color = vec3(0.12, 0.30, 0.74);
uniform vec3 horizon_col : source_color = vec3(0.52, 0.70, 0.90);
uniform vec3 ground_col : source_color = vec3(0.1, 0.1, 0.1);
uniform vec3 sun_col : source_color = vec3(1.0, 0.95, 0.85);
uniform vec3 cloud_lit : source_color = vec3(1.0);
uniform vec3 cloud_shade : source_color = vec3(0.4, 0.45, 0.55);
uniform vec3 sun_dir = vec3(0.0, 0.7, -0.7);
uniform vec2 wind_dir = vec2(1.0, 0.0);
uniform float wind_strength = 0.5;
uniform float sun_vis = 1.0;
uniform float cloud_cover = 0.4;
uniform float cloud_speed = 1.0;
uniform float stars = 0.0;
uniform float haze = 0.4;
'''

_UNI_THREE = '''uniform vec3 zenith_col, horizon_col, ground_col, sun_col, cloud_lit, cloud_shade, sun_dir;
uniform vec2 wind_dir;
uniform float wind_strength, sun_vis, cloud_cover, cloud_speed, stars, haze;
'''


def sky_shader() -> str:
    """شادر سماء Godot (shader_type sky). تمريرة الإشعاع (cubemap) أخفّ: بلا نجوم كثيفة وبثماني ضوضاء أقل."""
    return ("// TerrainForge sky — Godot 4.x. يُطبَّق تلقائياً من Level*.tscn عبر WorldEnvironment (لا إعداد يدوي).\n"
            "shader_type sky;\n\n" + _UNI_GODOT + "\n" + SKY_FN + "\nvoid sky() {\n"
            "\tCOLOR = tf_sky(EYEDIR, TIME, AT_CUBEMAP_PASS ? 2 : 5);\n}\n")


def sky_glsl() -> dict:
    """للمعاينة: يُحقن في ShaderMaterial (three.js). نفس SKY_FN."""
    return {"uniforms": _UNI_THREE, "fn": SKY_FN}


SKY_PARAMS = ("zenith_col", "horizon_col", "ground_col", "sun_col", "cloud_lit", "cloud_shade", "sun_dir", "wind_dir", "wind_strength",
              "sun_vis", "cloud_cover", "cloud_speed", "stars", "haze")


def shader_params(r: dict) -> Dict[str, object]:
    return {"zenith_col": r["zenith"], "horizon_col": r["horizon"], "ground_col": r["ground"], "sun_col": r["sun_color"], "cloud_lit": r["cloud_lit"],
            "cloud_shade": r["cloud_shade"], "sun_dir": r["sun_dir"], "wind_dir": r["wind_dir"], "wind_strength": r["wind_strength"], "sun_vis": r["sun_visible"],
            "cloud_cover": r["cloud_cover"], "cloud_speed": r["cloud_speed"], "stars": r["stars"], "haze": r["haze"]}


def _gd_val(v) -> str:
    if isinstance(v, str):
        c = _hex(v); return f"Color({c[0]:.4f}, {c[1]:.4f}, {c[2]:.4f}, 1)"
    if isinstance(v, (list, tuple)):
        return f"Vector{len(v)}({', '.join(f'{x:.5f}' for x in v)})"
    return f"{float(v):.4f}"


def tscn_parts(r: dict, quality: str, size_max_m: float, root: str) -> dict:
    """نصوص tscn لسماء الأجواء والبيئة (ضباب عادي دائماً، وحجمي في الجودة العالية فقط)."""
    ext = f'[ext_resource type="Shader" path="res://{root}/sky/tf_sky.gdshader" id="tf_sky_shader"]'
    params = "\n".join(f"shader_parameter/{k} = {_gd_val(v)}" for k, v in shader_params(r).items())
    sub = [f'[sub_resource type="ShaderMaterial" id="sky_mat"]\nshader = ExtResource("tf_sky_shader")\n{params}\n',
           f'[sub_resource type="Sky" id="sky"]\nsky_material = SubResource("sky_mat")\nprocess_mode = 1\nradiance_size = {2 if quality == "high" else 1}\n']
    dens = fog_density(size_max_m, r["fog_mult"])
    fc = _hex(r["fog_color"])
    env = ["ambient_light_source = 2", f"ambient_light_color = {_gd_val(r['ambient_color'])}", "ambient_light_sky_contribution = 0.35",
           "fog_enabled = true", f"fog_light_color = {_gd_val(r['fog_color'])}", f"fog_density = {dens:.6f}",
           f"fog_sky_affect = {min(1.0, 0.1 + 0.5 * r['haze']):.3f}", "fog_aerial_perspective = 0.3"]
    if quality == "high":
        env += ["volumetric_fog_enabled = true", f"volumetric_fog_density = {min(0.08, 0.004 * r['fog_mult']):.5f}",
                f"volumetric_fog_albedo = Color({fc[0]:.3f}, {fc[1]:.3f}, {fc[2]:.3f}, 1)", "volumetric_fog_length = 96.0", "volumetric_fog_sky_affect = 0.4"]
    return {"ext": ext, "sub": sub, "env": env}


def files(project) -> Dict[str, str]:
    """ملفات التصدير: شادر السماء وmood.json بالقيم المحسوبة (للمطوّر الذي يريد تغيير الجو من الكود)."""
    import json
    m = project.mood
    if not m.enabled:
        return {}
    r = resolve(m, project.wind)
    extra = {"tools/day_cycle.gd": day_cycle_gd(project)} if m.cycle_minutes > 0 else {}
    return {**extra, "sky/tf_sky.gdshader": sky_shader(),
            "sky/mood.json": json.dumps({"format": "terrainforge-mood", "preset": m.preset, "time_h": m.time_h, "resolved": r, "shader_params": shader_params(r)}, ensure_ascii=False, indent=1)}


# ── دورة النهار والليل الحيّة ──
CYCLE_N = 96          # عيّنات لليوم كاملاً (كل 15 دقيقة)


def cycle_table(project, n: int = CYCLE_N) -> dict:
    """جدول عيّنات لليوم كله من resolve نفسها (لا منطق ألوان مكرَّر): يُخبَز في day_cycle.gd ويُستعمل في المعاينة بالاستيفاء الخطي."""
    m, L = project.mood, project.lighting
    rows = [resolve(m.model_copy(update={"time_h": 24.0 * k / n}), project.wind) for k in range(n)]
    def col(k): return [r[k] for r in rows]
    ld = []
    for r in rows:
        ld.append(_dir(r["light_azimuth"], r["light_elevation"]))
    return {"n": n, "light_dir": ld, "light_color": col("light_color"), "light_energy": col("light_energy"),
            "ambient_color": col("ambient_color"), "ambient_energy": col("ambient_energy"), "exposure_ev": col("exposure_ev"), "fog_color": col("fog_color"),
            "zenith": col("zenith"), "horizon": col("horizon"), "ground": col("ground"), "sun_color": col("sun_color"), "sun_dir": col("sun_dir"),
            "sun_visible": col("sun_visible"), "cloud_lit": col("cloud_lit"), "cloud_shade": col("cloud_shade"), "stars": col("stars"), "day_factor": col("day_factor")}


def _arr(vals, kind: str) -> str:
    if kind == "color":
        return "PackedColorArray([" + ", ".join(_gd_val(v) for v in vals) + "])"
    if kind == "vec3":
        return "PackedVector3Array([" + ", ".join(f"Vector3({v[0]:.5f}, {v[1]:.5f}, {v[2]:.5f})" for v in vals) + "])"
    return "PackedFloat32Array([" + ", ".join(f"{float(v):.4f}" for v in vals) + "])"


def day_cycle_gd(project) -> str:
    t = cycle_table(project)
    m, L = project.mood, project.lighting
    return f'''extends Node
## دورة نهار وليل حيّة (TerrainForge): تحرّك الشمس/القمر وألوان السماء والضباب والإضاءة على جدول عيّنات يومي مخبوز من نفس الحسابات المستعملة في المعاينة.
## يُوصَل تلقائياً من level.gd. التحكم من الكود: set_time_of_day(ساعة 0..24)، و running = false للإيقاف.
const CYCLE_S := {m.cycle_minutes * 60.0:.1f}
const N := {t["n"]}
var running := true
var _t := {m.time_h / 24.0:.5f}
var _sun: DirectionalLight3D
var _env: Environment
var _sky: ShaderMaterial
var _ldir := {_arr(t["light_dir"], "vec3")}
var _lcol := {_arr(t["light_color"], "color")}
var _len := {_arr([L.sun_energy * v for v in t["light_energy"]], "f")}
var _acol := {_arr(t["ambient_color"], "color")}
var _aen := {_arr([L.ambient_energy * v for v in t["ambient_energy"]], "f")}
var _ev := {_arr([L.exposure + v for v in t["exposure_ev"]], "f")}
var _fog := {_arr(t["fog_color"], "color")}
var _zen := {_arr(t["zenith"], "color")}
var _hor := {_arr(t["horizon"], "color")}
var _gnd := {_arr(t["ground"], "color")}
var _scol := {_arr(t["sun_color"], "color")}
var _sdir := {_arr(t["sun_dir"], "vec3")}
var _svis := {_arr(t["sun_visible"], "f")}
var _clit := {_arr(t["cloud_lit"], "color")}
var _csh := {_arr(t["cloud_shade"], "color")}
var _stars := {_arr(t["stars"], "f")}
var _day := {_arr(t["day_factor"], "f")}

func setup(level: Node3D, _root_dir: String) -> void:
	_sun = level.get_node_or_null("Sun") as DirectionalLight3D
	var we := level.get_node_or_null("WorldEnvironment") as WorldEnvironment
	if we != null and we.environment != null:
		_env = we.environment
		if _env.sky != null:
			_sky = _env.sky.sky_material as ShaderMaterial
	_apply(_t)

func set_time_of_day(hour: float) -> void:
	_t = fposmod(hour / 24.0, 1.0)
	_apply(_t)

func get_time_of_day() -> float:
	return _t * 24.0

## 0 ليلاً … 1 نهاراً (تستعمله أصوات الطبيعة).
func day_factor() -> float:
	var f := _t * N
	var i := int(floor(f)) % N
	return lerpf(_day[i], _day[(i + 1) % N], f - floor(f))

func _process(delta: float) -> void:
	if not running or CYCLE_S <= 0.0:
		return
	_t = fposmod(_t + delta / CYCLE_S, 1.0)
	_apply(_t)

func _apply(t: float) -> void:
	var f := t * N
	var i := int(floor(f)) % N
	var j := (i + 1) % N
	var a := f - floor(f)
	if _sun != null:
		var ld := _ldir[i].lerp(_ldir[j], a).normalized()
		_sun.transform.basis = Basis.looking_at(-ld, Vector3.UP)
		_sun.light_color = _lcol[i].lerp(_lcol[j], a)
		_sun.light_energy = lerpf(_len[i], _len[j], a)
		_sun.shadow_enabled = _sun.light_energy > 0.05
	if _env != null:
		_env.ambient_light_color = _acol[i].lerp(_acol[j], a)
		_env.ambient_light_energy = lerpf(_aen[i], _aen[j], a)
		_env.fog_light_color = _fog[i].lerp(_fog[j], a)
		_env.tonemap_exposure = pow(2.0, lerpf(_ev[i], _ev[j], a))
	if _sky != null:
		_sky.set_shader_parameter("zenith_col", _zen[i].lerp(_zen[j], a))
		_sky.set_shader_parameter("horizon_col", _hor[i].lerp(_hor[j], a))
		_sky.set_shader_parameter("ground_col", _gnd[i].lerp(_gnd[j], a))
		_sky.set_shader_parameter("sun_col", _scol[i].lerp(_scol[j], a))
		_sky.set_shader_parameter("sun_dir", _sdir[i].lerp(_sdir[j], a).normalized())
		_sky.set_shader_parameter("sun_vis", lerpf(_svis[i], _svis[j], a))
		_sky.set_shader_parameter("cloud_lit", _clit[i].lerp(_clit[j], a))
		_sky.set_shader_parameter("cloud_shade", _csh[i].lerp(_csh[j], a))
		_sky.set_shader_parameter("stars", lerpf(_stars[i], _stars[j], a))
'''
