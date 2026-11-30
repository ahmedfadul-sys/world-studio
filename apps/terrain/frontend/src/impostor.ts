import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { modelFileUrl } from "./api";

/** يرسم صورة جانبية شفافة للموديل (LOD0) لتُستعمل كلوحة بعيدة (Billboard) في Godot بعد آخر مستوى LOD. */
export async function renderImpostor(id: string, quality: string, radius: number, height: number): Promise<Blob> {
  const r = await fetch(modelFileUrl(id, quality));
  if (!r.ok) throw new Error("الموديل غير جاهز");
  const gltf = await new GLTFLoader().parseAsync(await r.arrayBuffer(), "");
  const root = new THREE.Group();
  gltf.scene.traverse((n) => { const m = n as THREE.Mesh; if (m.isMesh && !/^lod[12]/i.test(m.name)) root.add(m.clone()); });
  gltf.scene.updateMatrixWorld(true);
  const w = Math.max(radius * 2, 0.1), h = Math.max(height, 0.1);
  const pxW = w >= h ? 384 : Math.max(64, Math.round((384 * w) / h)), pxH = w >= h ? Math.max(64, Math.round((384 * h) / w)) : 384;
  const canvas = document.createElement("canvas"); canvas.width = pxW; canvas.height = pxH;
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, preserveDrawingBuffer: true });
  renderer.setClearColor(0x000000, 0); renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene(); scene.add(root);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8f78, 1.5));
  const sun = new THREE.DirectionalLight(0xfff3dd, 2.2); sun.position.set(0.4, 1, 0.9); scene.add(sun);
  const cam = new THREE.OrthographicCamera(-w / 2, w / 2, h, 0, 0.01, 1000);
  cam.position.set(0, 0, 200); cam.lookAt(0, 0, 0);
  renderer.render(scene, cam);
  const blob = await new Promise<Blob | null>((res) => canvas.toBlob(res, "image/png"));
  root.traverse((n) => {
    const m = n as THREE.Mesh; if (!m.isMesh) return;
    m.geometry.dispose();
    (Array.isArray(m.material) ? m.material : [m.material]).forEach((mt) => { for (const v of Object.values(mt as unknown as Record<string, unknown>)) if (v instanceof THREE.Texture) v.dispose(); mt.dispose(); });
  });
  renderer.dispose(); renderer.forceContextLoss();
  if (!blob) throw new Error("تعذّر إنشاء الصورة");
  return blob;
}
