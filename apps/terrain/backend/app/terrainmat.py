"""مادة تضاريس PBR حقيقية لـ Godot (بديل الصورة المخبوزة الواحدة).

المشكلة: الـ GLB يحمل صورة لون واحدة (2048 بكسل لكل مرحلة) فتضيع تفاصيل الخامة الدقيقة ولا يوجد Normal ولا Roughness.
الحل: لكل مرحلة أقنعة توزيع (Splat) + لكل مادة خامتان فقط (فتبقى عينات الشادر قليلة):
    {id}_a.jpg   = Albedo (sRGB)
    {id}_n.png   = R,G = Normal (OpenGL) · B = Roughness · A = Height  (بيانات خطية، بلا sRGB)
والشادر (tf_terrain.gdshader) يمزجها عند التشغيل: تكرار كل tile_m متراً، كسر التكرار، مزج بالارتفاع، إسقاط ثلاثي على المنحدرات،
ثلج وبلل للطقس. إن غاب أي ملف يبقى الـ GLB بصورته المخبوزة (احتياط).
"""
from __future__ import annotations
import json, os
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

MAX_LAYERS = 8                 # 8 مواد × عينتان + قناعان = 18 عينة (يلزم Forward+/Mobile)
LAYER_PX = 1024
SPLAT_MAX_PX = 2048
ROOT_DIR = "terrain_pbr"

_IMG = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff")
_KEYS = {
    "albedo": ("_color", "_diff", "albedo", "basecolor", "base_color"),
    "normal": ("_nor_gl", "normalgl", "_normal"),
    "rough": ("_rough",),
    "height": ("_disp", "displacement", "_height"),
}
_REJECT = {"normal": ("_nor_dx", "normaldx")}


def find_map(mat: dict, kind: str) -> Optional[str]:
    """مسار خريطة (albedo/normal/rough/height): المسار الصريح في المادة ثم الاكتشاف داخل مجلد الحزمة."""
    explicit = {"albedo": mat.get("albedo"), "normal": mat.get("normal"), "rough": mat.get("roughness"), "height": mat.get("height")}[kind]
    if explicit and os.path.isfile(explicit):
        return explicit
    d = mat.get("pack")
    if d and os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            stem, ext = os.path.splitext(f.lower())
            if ext in _IMG and any(k in stem for k in _KEYS[kind]) and not any(r in stem for r in _REJECT.get(kind, ())):
                return os.path.join(d, f)
    return None


def _read(path: Optional[str], flags=cv2.IMREAD_COLOR) -> Optional[np.ndarray]:
    return cv2.imread(path, flags) if path else None


def _fit(img: np.ndarray, px: int) -> np.ndarray:
    h, w = img.shape[:2]
    if (h, w) == (px, px):
        return img
    return cv2.resize(img, (px, px), interpolation=cv2.INTER_AREA if max(h, w) > px else cv2.INTER_CUBIC)


_LAYER_CACHE: Dict[tuple, tuple] = {}


def _layer_key(mat: dict, surface) -> tuple:
    paths = tuple((k, find_map(mat, k)) for k in _KEYS)
    stamps = tuple((p, os.path.getmtime(p)) for _, p in paths if p)
    return (stamps, mat.get("color"), round(float(mat.get("roughness_value") or 0.9), 3), getattr(surface, "normal_convention", "GL"))


def layer_arrays(mat: dict, surface) -> Tuple[np.ndarray, np.ndarray, dict]:
    """(albedo RGB uint8، nrh RGBA uint8 = [normalR, normalG, roughness, height]، تقرير). المادة بلا خامة = لون ثابت 4×4. مخزَّنة مؤقتاً."""
    key = _layer_key(mat, surface)
    hit = _LAYER_CACHE.get(key)
    if hit is not None:
        return hit
    a = _read(find_map(mat, "albedo"))
    flat = a is None
    if flat:
        h = (mat.get("color") or "#808080").lstrip("#")
        rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)] if len(h) == 6 else [128, 128, 128]
        a = np.full((4, 4, 3), rgb[::-1], np.uint8)
        px = 4
    else:
        px = LAYER_PX
        a = _fit(a, px)
    n = _read(find_map(mat, "normal"))
    r = _read(find_map(mat, "rough"), cv2.IMREAD_GRAYSCALE)
    hgt = _read(find_map(mat, "height"), cv2.IMREAD_GRAYSCALE)
    nrh = np.zeros((px, px, 4), np.uint8)                       # RGBA
    if n is not None:
        n = _fit(n, px)
        nx, ny = n[..., 2].astype(np.float32), n[..., 1].astype(np.float32)   # BGR → R,G
        if getattr(surface, "normal_convention", "GL") == "DX":
            ny = 255.0 - ny
        nrh[..., 0], nrh[..., 1] = np.clip(nx, 0, 255).astype(np.uint8), np.clip(ny, 0, 255).astype(np.uint8)
    else:
        nrh[..., 0] = nrh[..., 1] = 128
    nrh[..., 2] = _fit(r, px) if r is not None else np.uint8(np.clip(float(mat.get("roughness_value", 0.9)), 0, 1) * 255)
    nrh[..., 3] = _fit(hgt, px) if hgt is not None else 128
    out = (a, nrh, {"flat": flat, "normal": n is not None, "rough": r is not None, "height": hgt is not None})
    if len(_LAYER_CACHE) > 24:
        _LAYER_CACHE.pop(next(iter(_LAYER_CACHE)))
    _LAYER_CACHE[key] = out
    return out


def layer_textures(mat: dict, surface) -> Tuple[bytes, bytes, dict]:
    """يبني (albedo.jpg, normal_rough_height.png, تقرير) لمادة للتصدير."""
    a, nrh, rep = layer_arrays(mat, surface)
    ok1, ja = cv2.imencode(".jpg", a, [cv2.IMWRITE_JPEG_QUALITY, 92])
    ok2, pn = cv2.imencode(".png", cv2.cvtColor(nrh, cv2.COLOR_RGBA2BGRA))
    if not (ok1 and ok2):
        raise RuntimeError("فشل ترميز خامة التضاريس")
    return ja.tobytes(), pn.tobytes(), rep


def pick_layers(pt, max_layers: int = MAX_LAYERS) -> List[str]:
    """أهم المواد حسب المساحة (متوسط الوزن) داخل المنطقة؛ الباقي يُدمج في الأقرب بإعادة التطبيع."""
    scored = sorted(((float(w.mean()), k) for k, w in pt.W.items() if float(w.max()) > 0.004), reverse=True)
    return [k for _, k in scored[:max_layers]]


def splat_arrays(pt, ids: List[str], tex_dims: Tuple[int, int]) -> List[np.ndarray]:
    """أقنعة توزيع RGBA uint8 (4 مواد لكل صورة) بنفس اتجاه الألبيدو المخبوز: الصف 0 = شمال. الأوزان مُطبَّعة على المواد المختارة."""
    ny, nx = pt.shape
    tw, th = tex_dims
    gx = np.broadcast_to(((np.arange(tw, dtype=np.float32) + 0.5) / tw * (nx - 1))[None, :], (th, tw)).copy()
    gy = np.broadcast_to(((np.arange(th, dtype=np.float32) + 0.5) / th * (ny - 1))[:, None], (th, tw)).copy()
    ws = np.stack([cv2.remap(pt.W[k].astype(np.float32), gx, gy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) for k in ids], axis=0)
    ws /= np.maximum(ws.sum(axis=0, keepdims=True), 1e-6)
    out = []
    for g in range(0, len(ids), 4):
        arr = np.zeros((th, tw, 4), np.uint8)
        for c in range(min(4, len(ids) - g)):
            arr[..., c] = np.clip(ws[g + c] * 255.0 + 0.5, 0, 255).astype(np.uint8)
        out.append(arr)
    return out


def bake_splats(pt, ids: List[str], tex_dims: Tuple[int, int]) -> List[bytes]:
    """نفس splat_arrays لكن PNG جاهز للتصدير."""
    out = []
    for arr in splat_arrays(pt, ids, tex_dims):
        ok, png = cv2.imencode(".png", cv2.cvtColor(arr, cv2.COLOR_RGBA2BGRA))
        if not ok:
            raise RuntimeError("فشل ترميز قناع التوزيع")
        out.append(png.tobytes())
    return out


def splat_dims(region: Tuple[float, float, float, float], grid_nx: int) -> Tuple[int, int]:
    x0, y0, x1, y1 = region
    Lx, Ly = x1 - x0, y1 - y0
    px = int(min(SPLAT_MAX_PX, max(256, 2 * grid_nx)))
    return (px, max(2, int(round(px * Ly / Lx)))) if Lx >= Ly else (max(2, int(round(px * Lx / Ly))), px)


def _safe(s: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in s) or "m"


def build_shader(n_layers: int, n_splats: int, surface) -> str:
    """شادر Godot مولَّد لعدد المواد الفعلي. الألوان خطية؛ Normal بصيغة OpenGL ويُعاد توجيهه إلى العالم (إسقاط من أعلى/جوانب)."""
    sf = surface
    decl = "\n".join(
        [f"uniform sampler2D splat_{i} : filter_linear, repeat_disable;" for i in range(n_splats)]
        + [f"uniform sampler2D alb_{i} : source_color, filter_linear_mipmap_anisotropic, repeat_enable;\n"
           f"uniform sampler2D nrh_{i} : filter_linear_mipmap_anisotropic, repeat_enable;" for i in range(n_layers)]
        + [f"uniform float tile_{i} = 10.0;" for i in range(n_layers)])
    weights = "\n".join(
        f"\tw[{i}] = splat_{i // 4}_s.{'rgba'[i % 4]};" for i in range(n_layers))
    splat_reads = "\n".join(f"\tvec4 splat_{i}_s = texture(splat_{i}, suv);" for i in range(n_splats))
    layer_calls = "\n".join(
        f"\tif (w[{i}] > 0.004) {{ lay(alb_{i}, nrh_{i}, tile_{i}, w[{i}], wp, dpx, dpy, nrm, st, a_acc, n_acc, r_acc, h_acc, wt_acc); }}" for i in range(n_layers))
    return f'''shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;
// Generated by TerrainForge: blends {n_layers} PBR materials with splat masks. Do not edit (regenerated on every export).
{decl}
uniform vec2 level_size = vec2(1000.0, 1000.0);
uniform float normal_strength = {sf.normal_strength:.3f};
uniform float break_strength = {sf.break_strength if sf.break_tiling else 0.0:.3f};
uniform float break_scale_m = {sf.break_scale_m:.2f};
uniform float height_contrast = {sf.height_contrast if sf.height_blend else 0.0:.3f};
uniform float triplanar_blend = {sf.triplanar_blend if sf.triplanar else 0.0:.3f};
uniform float wet = 0.0;
uniform float snow = 0.0;
varying vec3 wpos;
varying vec3 wnrm;

float hash21(vec2 p) {{
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}}
float vnoise(vec2 p) {{
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash21(i), hash21(i + vec2(1, 0)), f.x), mix(hash21(i + vec2(0, 1)), hash21(i + vec2(1, 1)), f.x), f.y);
}}

void vertex() {{
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}}

// One tap with tiling break: two samples (rotated/offset) blended by large-scale noise.
// textureGrad with explicit derivatives keeps mip selection valid inside divergent branches.
void tap(sampler2D alb, sampler2D nrh, vec2 uv, vec2 ddx, vec2 ddy, vec2 world_xz, out vec3 a, out vec4 n) {{
	vec4 n1 = textureGrad(nrh, uv, ddx, ddy);
	vec3 a1 = textureGrad(alb, uv, ddx, ddy).rgb;
	if (break_strength > 0.001) {{
		vec2 uv2 = vec2(uv.y * 0.83 + 0.37, -uv.x * 0.83 + 0.71);
		vec2 dx2 = vec2(ddx.y, -ddx.x) * 0.83;
		vec2 dy2 = vec2(ddy.y, -ddy.x) * 0.83;
		float m = smoothstep(0.35, 0.65, vnoise(world_xz / break_scale_m * 3.0));
		vec3 a2 = textureGrad(alb, uv2, dx2, dy2).rgb;
		vec4 n2 = textureGrad(nrh, uv2, dx2, dy2);
		n2.xy = vec2(n2.y, 1.0 - n2.x);          // 90 degree rotation: rotate the normal xy as well
		float k = m * break_strength;
		a = mix(a1, a2, k);
		n = mix(n1, n2, k);
	}} else {{
		a = a1;
		n = n1;
	}}
}}

void lay(sampler2D alb, sampler2D nrh, float tile, float w, vec3 wp, vec3 dpx, vec3 dpy, vec3 nrm, float st,
		inout vec3 a_acc, inout vec3 n_acc, inout float r_acc, inout float h_acc, inout float wt_acc) {{
	vec3 a; vec4 n;
	tap(alb, nrh, wp.xz / tile, dpx.xz / tile, dpy.xz / tile, wp.xz, a, n);
	vec2 t = n.xy * 2.0 - 1.0;
	vec3 pert = vec3(t.x, 0.0, -t.y);              // top projection: u=+x, OpenGL green (image up) = -z
	float rg = n.b;
	float ah = n.a;
	if (st > 0.01 && triplanar_blend > 0.001) {{
		vec3 af; vec4 nf;
		vec3 as_; vec4 ns;
		tap(alb, nrh, vec2(wp.x, -wp.y) / tile, vec2(dpx.x, -dpx.y) / tile, vec2(dpy.x, -dpy.y) / tile, wp.xz, af, nf);   // front (Z axis)
		tap(alb, nrh, vec2(wp.z, -wp.y) / tile, vec2(dpx.z, -dpx.y) / tile, vec2(dpy.z, -dpy.y) / tile, wp.xz, as_, ns);  // side (X axis)
		vec3 bw = pow(abs(nrm), vec3(mix(8.0, 2.0, triplanar_blend)));
		bw /= (bw.x + bw.y + bw.z);
		vec2 tf = nf.xy * 2.0 - 1.0;
		vec2 ts = ns.xy * 2.0 - 1.0;
		vec3 pf = vec3(tf.x, tf.y, 0.0);
		vec3 ps = vec3(0.0, ts.y, ts.x);
		vec3 a_tri = a * bw.y + af * bw.z + as_ * bw.x;
		vec3 p_tri = pert * bw.y + pf * bw.z + ps * bw.x;
		float r_tri = rg * bw.y + nf.b * bw.z + ns.b * bw.x;
		float h_tri = ah * bw.y + nf.a * bw.z + ns.a * bw.x;
		a = mix(a, a_tri, st);
		pert = mix(pert, p_tri, st);
		rg = mix(rg, r_tri, st);
		ah = mix(ah, h_tri, st);
	}}
	// height blend: the taller material shows through at borders
	float hw = w * clamp(1.0 + (ah - 0.5) * 6.0 * height_contrast, 0.15, 2.5);
	a_acc += a * hw;
	n_acc += pert * normal_strength * hw;
	r_acc += rg * hw;
	h_acc += ah * hw;
	wt_acc += hw;
}}

void fragment() {{
	vec2 suv = UV;
	vec3 wp = wpos;
	vec3 dpx = dFdx(wp);
	vec3 dpy = dFdy(wp);
	vec3 nrm = normalize(wnrm);
	float st = 1.0 - smoothstep(0.55, 0.82, nrm.y);      // 0 flat, 1 cliff
	float w[{max(n_layers, 1)}];
{splat_reads}
{weights}
	vec3 a_acc = vec3(0.0);
	vec3 n_acc = vec3(0.0);
	float r_acc = 0.0;
	float h_acc = 0.0;
	float wt_acc = 0.0;
{layer_calls}
	wt_acc = max(wt_acc, 0.0001);
	vec3 alb_c = a_acc / wt_acc;
	vec3 pert = n_acc / wt_acc;
	float rough = r_acc / wt_acc;
	// large-scale colour variation (breaks the carpet look at distance)
	if (break_strength > 0.001) {{
		float m1 = vnoise(wp.xz / break_scale_m);
		float m2 = vnoise(wp.xz / (break_scale_m * 2.3) + 17.0);
		alb_c *= 1.0 + (m1 - 0.5) * 0.45 * break_strength;
		alb_c.r *= 1.0 + (m2 - 0.5) * 0.12 * break_strength;
		alb_c.b *= 1.0 - (m2 - 0.5) * 0.12 * break_strength;
	}}
	// world normal = normalize(N + perturbation), then to view space
	vec3 nw = normalize(nrm + pert);
	vec3 nview = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);
	NORMAL = nview;
	// wet
	alb_c *= 1.0 - 0.35 * wet;
	rough = rough * (1.0 - 0.6 * wet);
	// snow on up-facing surfaces
	float sn = snow * smoothstep(0.55, 0.9, nw.y);
	alb_c = mix(alb_c, vec3(0.9, 0.93, 0.97), sn);
	rough = mix(rough, 0.55, sn);
	ALBEDO = alb_c;
	ROUGHNESS = clamp(rough, 0.05, 1.0);
	METALLIC = 0.0;
	SPECULAR = 0.35;
}}
'''


SETUP_GD = '''extends Node
## يطبّق مادة التضاريس PBR (أقنعة توزيع + خامات Poly Haven) على تضاريس المرحلة. يُستدعى من level.gd قبل الطقس.
## إن غاب أي ملف تبقى الصورة المخبوزة في الـ GLB (احتياط).

func _tex(path: String, srgb: bool) -> Texture2D:
	var t := load(path) as Texture2D
	if t == null:
		return null
	var img := t.get_image()
	if img == null:
		return t
	if img.is_compressed():
		img.decompress()
	if not img.has_mipmaps():
		img.generate_mipmaps()
	return ImageTexture.create_from_image(img)

func setup(level: Node3D, level_dir: String, root_dir: String) -> void:
	var cfg_path := level_dir + "/terrain_pbr.json"
	if not FileAccess.file_exists(cfg_path):
		return
	var cfg = JSON.parse_string(FileAccess.get_file_as_string(cfg_path))
	if typeof(cfg) != TYPE_DICTIONARY:
		return
	var sh: Shader = load(level_dir + "/tf_terrain.gdshader") as Shader
	if sh == null:
		return
	var mat := ShaderMaterial.new()
	mat.shader = sh
	for i in cfg["splats"].size():
		var st := _tex(level_dir + "/" + String(cfg["splats"][i]), false)
		if st == null:
			return
		mat.set_shader_parameter("splat_%d" % i, st)
	for i in cfg["layers"].size():
		var L: Dictionary = cfg["layers"][i]
		var a := _tex(root_dir + "/terrain_pbr/" + String(L["albedo"]), true)
		var n := _tex(root_dir + "/terrain_pbr/" + String(L["nrh"]), false)
		if a == null or n == null:
			return
		mat.set_shader_parameter("alb_%d" % i, a)
		mat.set_shader_parameter("nrh_%d" % i, n)
		mat.set_shader_parameter("tile_%d" % i, float(L["tile_m"]))
	mat.set_meta("tf_pbr", true)
	for n in level.find_children("Terrain*", "MeshInstance3D", true, false):
		var mi := n as MeshInstance3D
		if mi.mesh == null:
			continue
		mi.set_surface_override_material(0, mat)
'''


def level_files(project, pt, region, grid_nx: int, lib: Dict[str, dict], folder: str, shared: Dict[str, bytes], root: str) -> Tuple[Dict[str, bytes], dict]:
    """ملفات مرحلة واحدة (داخل مجلدها) + تسجيل الخامات المشتركة في `shared` (مسار نسبي إلى ROOT ← بايتات)."""
    ids = pick_layers(pt)
    if not ids:
        return {}, {"layers": []}
    sf = project.surface
    layers = []
    for k in ids:
        m = lib.get(k) or {"id": k, "color": "#808080", "tile_m": 10.0}
        s = _safe(k)
        if f"{ROOT_DIR}/{s}_a.jpg" not in shared:
            ja, pn, rep = layer_textures(m, sf)
            shared[f"{ROOT_DIR}/{s}_a.jpg"], shared[f"{ROOT_DIR}/{s}_n.png"] = ja, pn
        layers.append({"id": k, "albedo": f"{s}_a.jpg", "nrh": f"{s}_n.png", "tile_m": float(m.get("tile_m") or 10.0)})
    splats = bake_splats(pt, ids, splat_dims(region, grid_nx))
    files = {f"{folder}/splat_{i}.png": b for i, b in enumerate(splats)}
    files[f"{folder}/tf_terrain.gdshader"] = build_shader(len(ids), len(splats), sf).encode("utf-8")
    cfg = {"format": "TFPBR v1", "layers": layers, "splats": [f"splat_{i}.png" for i in range(len(splats))],
           "note": "Albedo=*_a.jpg · *_n.png: R,G=Normal(GL) B=Roughness A=Height"}
    files[f"{folder}/terrain_pbr.json"] = json.dumps(cfg, ensure_ascii=False, indent=1).encode("utf-8")
    return files, {"layers": ids}


def preview_bundle(project, pt, region, grid_nx: int, lib: Dict[str, dict], px: int = 512) -> Optional[dict]:
    """حزمة معاينة المتصفح: مصفوفتان خامّتان (albedo/nrh) بدقة px + قناعا توزيع، كلها بايتات RGBA خام (بلا ترميز؛ تفادي premultiply)."""
    ids = pick_layers(pt)
    if not ids:
        return None
    sf = project.surface
    alb, nrh, tiles = [], [], []
    for k in ids:
        m = lib.get(k) or {"id": k, "color": "#808080", "tile_m": 10.0}
        a, n, _ = layer_arrays(m, sf)
        a4 = np.dstack([cv2.resize(a, (px, px), interpolation=cv2.INTER_AREA if a.shape[0] > px else cv2.INTER_LINEAR)[..., ::-1], np.full((px, px), 255, np.uint8)])
        n4 = cv2.resize(n, (px, px), interpolation=cv2.INTER_AREA if n.shape[0] > px else cv2.INTER_LINEAR)
        alb.append(np.ascontiguousarray(a4).tobytes()); nrh.append(np.ascontiguousarray(n4).tobytes()); tiles.append(float(m.get("tile_m") or 10.0))
    dims = splat_dims(region, grid_nx)
    dims = (max(2, dims[0] // 2), max(2, dims[1] // 2))                 # المعاينة بنصف الدقة
    sp = splat_arrays(pt, ids, dims)
    cfg = {"layers": ids, "tiles": tiles, "px": px, "splat_dims": list(dims), "splats": len(sp), "region": list(region),
           "surface": {"normal_strength": sf.normal_strength, "break_strength": sf.break_strength if sf.break_tiling else 0.0, "break_scale_m": sf.break_scale_m,
                       "height_contrast": sf.height_contrast if sf.height_blend else 0.0, "triplanar_blend": sf.triplanar_blend if sf.triplanar else 0.0}}
    return {"cfg": cfg, "alb": b"".join(alb), "nrh": b"".join(nrh), "splats": [np.ascontiguousarray(x).tobytes() for x in sp]}
