import * as THREE from "three";

/** مادة التضاريس PBR للمعاينة: نفس فكرة شادر Godot (أقنعة توزيع + Albedo/Normal/Roughness/Height لكل مادة، كسر تكرار، مزج بالارتفاع، إسقاط ثلاثي).
 *  تُحقن في MeshStandardMaterial فتبقى الإضاءة والظلال والضباب والسماء كما هي. */
interface Cfg { layers: string[]; tiles: number[]; px: number; splat_dims: [number, number]; splats: number; region: number[];
  surface: { normal_strength: number; break_strength: number; break_scale_m: number; height_contrast: number; triplanar_blend: number } }

const MAXL = 8;
const FUNCS = /* glsl */ `
varying vec3 vTfW;
varying vec3 vTfN;
varying vec2 vTfUv;
uniform sampler2D uSplat0;
uniform sampler2D uSplat1;
uniform sampler2DArray uAlb;
uniform sampler2DArray uNrh;
uniform float uTile[${MAXL}];
uniform int uN;
uniform int uSplatCount;
uniform float uNormalStrength;
uniform float uBreakStrength;
uniform float uBreakScale;
uniform float uHeightContrast;
uniform float uTriBlend;
float tfHash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float tfNoise(vec2 p) {
  vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(tfHash(i), tfHash(i + vec2(1.0, 0.0)), f.x), mix(tfHash(i + vec2(0.0, 1.0)), tfHash(i + vec2(1.0, 1.0)), f.x), f.y);
}
void tfTap(float layer, vec2 uv, vec2 ddx, vec2 ddy, vec2 wxz, out vec3 a, out vec4 n) {
  vec4 n1 = textureGrad(uNrh, vec3(uv, layer), ddx, ddy);
  vec3 a1 = textureGrad(uAlb, vec3(uv, layer), ddx, ddy).rgb;
  if (uBreakStrength > 0.001) {
    vec2 uv2 = vec2(uv.y * 0.83 + 0.37, -uv.x * 0.83 + 0.71);
    vec2 dx2 = vec2(ddx.y, -ddx.x) * 0.83;
    vec2 dy2 = vec2(ddy.y, -ddy.x) * 0.83;
    float m = smoothstep(0.35, 0.65, tfNoise(wxz / uBreakScale * 3.0));
    vec3 a2 = textureGrad(uAlb, vec3(uv2, layer), dx2, dy2).rgb;
    vec4 n2 = textureGrad(uNrh, vec3(uv2, layer), dx2, dy2);
    n2.xy = vec2(n2.y, 1.0 - n2.x);
    float k = m * uBreakStrength;
    a = mix(a1, a2, k); n = mix(n1, n2, k);
  } else { a = a1; n = n1; }
}
`;

const MAP_FRAG = /* glsl */ `
vec3 tfWp = vTfW;
vec3 tfDpx = dFdx(tfWp);
vec3 tfDpy = dFdy(tfWp);
vec3 tfNrm = normalize(vTfN);
float tfSt = 1.0 - smoothstep(0.55, 0.82, tfNrm.y);
vec4 tfS0 = texture2D(uSplat0, vTfUv);
vec4 tfS1 = uSplatCount > 1 ? texture2D(uSplat1, vTfUv) : vec4(0.0);
float tfW[8] = float[8](tfS0.r, tfS0.g, tfS0.b, tfS0.a, tfS1.r, tfS1.g, tfS1.b, tfS1.a);
vec3 tfA = vec3(0.0); vec3 tfPert = vec3(0.0); float tfR = 0.0; float tfWt = 0.0;
for (int i = 0; i < uN; i++) {
  float w = tfW[i];
  if (w > 0.004) {
    float L = float(i); float tile = uTile[i];
    vec3 a; vec4 n;
    tfTap(L, tfWp.xz / tile, tfDpx.xz / tile, tfDpy.xz / tile, tfWp.xz, a, n);
    vec2 t = n.xy * 2.0 - 1.0;
    vec3 pert = vec3(t.x, 0.0, -t.y);
    float rg = n.b; float ah = n.a;
    if (tfSt > 0.01 && uTriBlend > 0.001) {
      vec3 af; vec4 nf; vec3 as_; vec4 ns;
      tfTap(L, vec2(tfWp.x, -tfWp.y) / tile, vec2(tfDpx.x, -tfDpx.y) / tile, vec2(tfDpy.x, -tfDpy.y) / tile, tfWp.xz, af, nf);
      tfTap(L, vec2(tfWp.z, -tfWp.y) / tile, vec2(tfDpx.z, -tfDpx.y) / tile, vec2(tfDpy.z, -tfDpy.y) / tile, tfWp.xz, as_, ns);
      vec3 bw = pow(abs(tfNrm), vec3(mix(8.0, 2.0, uTriBlend)));
      bw /= (bw.x + bw.y + bw.z);
      vec2 tf = nf.xy * 2.0 - 1.0; vec2 ts = ns.xy * 2.0 - 1.0;
      a = mix(a, a * bw.y + af * bw.z + as_ * bw.x, tfSt);
      pert = mix(pert, pert * bw.y + vec3(tf.x, tf.y, 0.0) * bw.z + vec3(0.0, ts.y, ts.x) * bw.x, tfSt);
      rg = mix(rg, rg * bw.y + nf.b * bw.z + ns.b * bw.x, tfSt);
      ah = mix(ah, ah * bw.y + nf.a * bw.z + ns.a * bw.x, tfSt);
    }
    float hw = w * clamp(1.0 + (ah - 0.5) * 6.0 * uHeightContrast, 0.15, 2.5);
    tfA += a * hw; tfPert += pert * uNormalStrength * hw; tfR += rg * hw; tfWt += hw;
  }
}
tfWt = max(tfWt, 0.0001);
tfA /= tfWt; tfPert /= tfWt; tfR /= tfWt;
if (uBreakStrength > 0.001) {
  float m1 = tfNoise(tfWp.xz / uBreakScale);
  float m2 = tfNoise(tfWp.xz / (uBreakScale * 2.3) + 17.0);
  tfA *= 1.0 + (m1 - 0.5) * 0.45 * uBreakStrength;
  tfA.r *= 1.0 + (m2 - 0.5) * 0.12 * uBreakStrength;
  tfA.b *= 1.0 - (m2 - 0.5) * 0.12 * uBreakStrength;
}
diffuseColor.rgb = tfA;
`;

async function bin(url: string, signal?: AbortSignal): Promise<ArrayBuffer> {
  const r = await fetch(url, { signal }); if (!r.ok) throw new Error(`pbr ${r.status}`); return r.arrayBuffer();
}

/** يطبّق مادة PBR على شبكة التضاريس. يعيد دالة تنظيف، أو null إن لم تتوفر الحزمة (تبقى الصورة المخبوزة). */
export async function applyTerrainPbr(terrain: THREE.Mesh, key: string, aniso: number, signal?: AbortSignal): Promise<(() => void) | null> {
  const cfg: Cfg = await (await fetch(`/api/pbr/${key}/cfg`, { signal })).json();
  const n = cfg.layers.length; if (!n || n > MAXL) return null;
  const [alb, nrh] = await Promise.all([bin(`/api/pbr/${key}/alb`, signal), bin(`/api/pbr/${key}/nrh`, signal)]);
  const splats = await Promise.all(Array.from({ length: cfg.splats }, (_, i) => bin(`/api/pbr/${key}/splat${i}`, signal)));
  if (signal?.aborted) return null;
  const mkArr = (buf: ArrayBuffer, srgb: boolean) => {
    const t = new THREE.DataArrayTexture(new Uint8Array(buf), cfg.px, cfg.px, n);
    t.format = THREE.RGBAFormat; t.type = THREE.UnsignedByteType; t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.wrapS = t.wrapT = THREE.RepeatWrapping; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = true; t.anisotropy = aniso; t.needsUpdate = true;
    return t;
  };
  const tA = mkArr(alb, true), tN = mkArr(nrh, false);
  const [sw, sh] = cfg.splat_dims;
  const mkSplat = (buf: ArrayBuffer | undefined) => {
    const t = new THREE.DataTexture(new Uint8Array(buf ?? new ArrayBuffer(4 * sw * sh)), sw, sh, THREE.RGBAFormat);
    t.colorSpace = THREE.NoColorSpace; t.minFilter = t.magFilter = THREE.LinearFilter; t.generateMipmaps = false; t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true;
    return t;
  };
  const s0 = mkSplat(splats[0]), s1 = mkSplat(splats[1]);
  const sf = cfg.surface, tiles = Array.from({ length: MAXL }, (_, i) => cfg.tiles[i] ?? 10);
  const mat = terrain.material as THREE.MeshStandardMaterial;
  const prevMap = mat.map;
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, {
      uSplat0: { value: s0 }, uSplat1: { value: s1 }, uAlb: { value: tA }, uNrh: { value: tN }, uTile: { value: tiles }, uN: { value: n }, uSplatCount: { value: cfg.splats },
      uNormalStrength: { value: sf.normal_strength }, uBreakStrength: { value: sf.break_strength }, uBreakScale: { value: sf.break_scale_m }, uHeightContrast: { value: sf.height_contrast }, uTriBlend: { value: sf.triplanar_blend },
    });
    shader.vertexShader = shader.vertexShader
      .replace("void main() {", "varying vec3 vTfW;\nvarying vec3 vTfN;\nvarying vec2 vTfUv;\nvoid main() {")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvTfW = (modelMatrix * vec4(transformed, 1.0)).xyz;\nvTfN = normalize(mat3(modelMatrix) * objectNormal);\nvTfUv = uv;");
    shader.fragmentShader = shader.fragmentShader
      .replace("void main() {", FUNCS + "\nvoid main() {")
      .replace("#include <map_fragment>", "#include <map_fragment>\n" + MAP_FRAG)
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = clamp(tfR, 0.05, 1.0);")
      .replace("#include <normal_fragment_maps>", "#include <normal_fragment_maps>\n{ vec3 nWd = normalize(inverseTransformDirection(normal, viewMatrix)); nWd = normalize(nWd + tfPert); normal = normalize((viewMatrix * vec4(nWd, 0.0)).xyz); }");
  };
  mat.customProgramCacheKey = () => `tfpbr${n}`;
  mat.map = null; mat.color.set(0xffffff); mat.needsUpdate = true;
  return () => { s0.dispose(); s1.dispose(); tA.dispose(); tN.dispose(); mat.onBeforeCompile = () => undefined; mat.map = prevMap; mat.needsUpdate = true; };
}
