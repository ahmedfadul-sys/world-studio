"""تقسيم العالم إلى مراحل وتصديرها لـ Godot: ZIP فيه مجلد لكل مرحلة (Level1/Level1.tscn + terrain.glb + level.gd).

العالم واحد، والمرحلة مستطيل منه. كل مرحلة تُخبز من العالم نفسه بالإحداثيات المطلقة فتتطابق الحواف بين المراحل المتجاورة،
وملف world_levels.json يحمل موضع كل مرحلة في العالم لإعادة ضمّها في اللعبة عند الحاجة.
"""
from __future__ import annotations
import json, math, re, zipfile
from typing import Callable
from . import glb as glb_mod, godotenv, hdri as hdri_mod, models as models_mod, scatterdata, wind as wind_mod, waterfx, naturegd, moods as moods_mod, terrainmat, realism, materials as materials_mod, weather as weather_mod, audio as audio_mod

ROOT = "World_Game"

_GD = '''extends Node3D
## تصادم التضاريس: يأتي من الاستيراد (Terrain-col) مع احتياط هنا.
## أعداء: مجموعة enemy_spawn، الزعيم: boss_spawn، اللاعب: player_start.
## (قديم) يُنشئ تصادماً لتضاريس المرحلة عند التشغيل. المرحلة تبدأ عند (0,0,0) وأبعادها في level.json.
func _ready() -> void:
	# نثر الطبيعة (MultiMesh + LOD + رياح) يُبنى تلقائياً من scatter/index.json إن وُجد.
	var base := get_script().resource_path.get_base_dir()
	var loader_path := base.get_base_dir() + "/tools/nature_loader.gd"
	if ResourceLoader.exists(loader_path) and FileAccess.file_exists(base + "/scatter/index.json"):
		var nat := Node3D.new()
		nat.name = "Nature"
		nat.set_script(load(loader_path))
		add_child(nat)
		nat.call("build", base, base.get_base_dir())
	# مادة التضاريس PBR (أقنعة توزيع + Albedo/Normal/Roughness لكل مادة) تحلّ محل الصورة المخبوزة.
	var tpbr_path := base.get_base_dir() + "/tools/terrain_pbr.gd"
	if ResourceLoader.exists(tpbr_path):
		var tp := Node.new()
		tp.name = "TerrainPBR"
		tp.set_script(load(tpbr_path))
		add_child(tp)
		tp.call("setup", self, base, base.get_base_dir())
	# واقعية إضافية: ظلال ناعمة، تصفية مائلة، TAA، إزالة الحزوز (tools/realism.gd).
	var real_path := base.get_base_dir() + "/tools/realism.gd"
	if ResourceLoader.exists(real_path):
		var rz := Node.new()
		rz.name = "Realism"
		rz.set_script(load(real_path))
		add_child(rz)
		rz.call("setup", self)
	# شادر الماء (عمق + انكسار + رغوة) على أسطح TF_Water.
	var water_path := base.get_base_dir() + "/tools/water_setup.gd"
	if ResourceLoader.exists(water_path):
		var ws := Node.new()
		ws.name = "WaterSetup"
		ws.set_script(load(water_path))
		add_child(ws)
		ws.call("setup", self, base.get_base_dir())
	# الطقس (مطر/ثلج/عاصفة رملية + سطح مبلل أو ثلجي) إن صُدِّر.
	var weather_path := base.get_base_dir() + "/tools/weather_setup.gd"
	if ResourceLoader.exists(weather_path):
		var wx := Node.new()
		wx.name = "WeatherSetup"
		wx.set_script(load(weather_path))
		add_child(wx)
		wx.call("setup", self, base.get_base_dir())
	# دورة النهار والليل الحيّة ثم أصوات الطبيعة (الأصوات تقرأ وقت اليوم من الدورة).
	var cycle_path := base.get_base_dir() + "/tools/day_cycle.gd"
	if ResourceLoader.exists(cycle_path):
		var dc := Node.new()
		dc.name = "DayCycleSetup"
		dc.set_script(load(cycle_path))
		add_child(dc)
		dc.call("setup", self, base.get_base_dir())
	var amb_path := base.get_base_dir() + "/tools/ambience.gd"
	if ResourceLoader.exists(amb_path):
		var am := Node.new()
		am.name = "AmbienceSetup"
		am.set_script(load(amb_path))
		add_child(am)
		am.call("setup", self, base.get_base_dir())
	# التصادم يُولَّد عند الاستيراد (الاسم Terrain-col)؛ هذا احتياط إن لم يوجد.
	for n in find_children("Terrain*", "MeshInstance3D", true, false):
		var has_body := false
		for c in n.get_children():
			if c is StaticBody3D:
				has_body = true
		if not has_body:
			(n as MeshInstance3D).create_trimesh_collision()
'''


def level_folder(i: int) -> str:
    return f"Level{i + 1}"


def validate_levels(project) -> list[str]:
    errs, w = [], project.world
    ids = set()
    for i, lv in enumerate(project.levels):
        if lv.id in ids:
            errs.append(f"معرّف مكرر: {lv.id}")
        ids.add(lv.id)
        if lv.points is not None and (len(lv.points) < 3 or any(not (0 <= px <= w.size_x_m + 1e-6 and 0 <= py <= w.size_y_m + 1e-6) for px, py in lv.points)):
            errs.append(f"حدود المرحلة {i + 1} غير صالحة (3 نقاط على الأقل داخل العالم)")
            continue
        if lv.x_m + lv.w_m > w.size_x_m + 1e-6 or lv.y_m + lv.h_m > w.size_y_m + 1e-6:
            errs.append(f"المرحلة {i + 1} تخرج عن حدود العالم")
    return errs


def _marker_nodes(markers: list) -> str:
    """عقد Marker3D: أعداء (enemy_spawn)، زعماء (boss_spawn)، بداية اللاعب، وبقية النقاط (poi). الارتفاع من التضاريس نفسها."""
    out, seen = [], {}
    for m in markers:
        k = m["kind"]
        if m["type"] == "site":
            grp, pre = "site", "Site"
        elif k == "enemy":
            grp, pre = "enemy_spawn", "Enemy"
        elif k == "boss":
            grp, pre = "boss_spawn", "Boss"
        elif k == "player_start":
            grp, pre = "player_start", "PlayerStart"
        else:
            grp, pre = "poi", "Poi"
        seen[pre] = seen.get(pre, 0) + 1
        nm = f"{pre}_{seen[pre]}"
        label = str(m["name"]).replace("\\", "/").replace('"', "'")
        yaw = math.radians(float(m.get("yaw_deg", 0.0))); c, sn = math.cos(yaw), math.sin(yaw)
        extra = ""
        if k == "enemy":
            et = re.sub(r"[^A-Za-z0-9_-]", "_", str(m.get("enemy_type", "")))
            extra = f'metadata/enemy_type = "{et}"\nmetadata/count = {int(m.get("count", 1))}\nmetadata/patrol_m = {float(m.get("patrol_m", 0.0)):.2f}\n'
        out.append(f'[node name="{nm}" type="Marker3D" parent="Markers" groups=["{grp}"]]\n'
                   f'transform = Transform3D({c:.5f}, 0, {sn:.5f}, 0, 1, 0, {-sn:.5f}, 0, {c:.5f}, {m["x"]:.3f}, {m["z"]:.3f}, {-m["y"]:.3f})\n{extra}'
                   f'metadata/label = "{label}"\nmetadata/kind = "{k}"\nmetadata/radius_m = {float(m["radius_m"]):.2f}\n'
                   f'metadata/difficulty = {int(m.get("difficulty", 0))}\n'
                   f'metadata/level_min = {int(m.get("level_min", 1))}\nmetadata/level_max = {int(m.get("level_max", 1))}\n')
    return "\n".join(out)


def tscn(name: str, size_x: float, size_z: float, zmid: float, markers: list | None = None, lt: dict | None = None, size_max: float | None = None) -> str:
    cx, cz = size_x / 2, -size_z / 2
    lt = lt or godotenv.lighting_for(_DefaultProject())
    parts = godotenv.scene_parts(lt, size_max or max(size_x, size_z))
    return f'''[gd_scene load_steps={4 + parts["n"]} format=3]

[ext_resource type="PackedScene" path="res://{ROOT}/{name}/terrain.glb" id="1_terrain"]
[ext_resource type="Script" path="res://{ROOT}/{name}/level.gd" id="2_script"]
{parts["ext"]}

{parts["sub"]}
[node name="{name}" type="Node3D"]
script = ExtResource("2_script")
metadata/size_m = Vector2({size_x:.3f}, {size_z:.3f})

[node name="Terrain" parent="." instance=ExtResource("1_terrain")]

[node name="Sun" type="DirectionalLight3D" parent="."]
{parts["sun"]}

[node name="WorldEnvironment" type="WorldEnvironment" parent="."]
environment = SubResource("env")
{parts["cam_line"]}

[node name="Markers" type="Node3D" parent="."]

{_marker_nodes(markers or [])}
[node name="PlayerStart" type="Marker3D" parent="."]
transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, {cx:.1f}, {zmid + 5:.1f}, {cz:.1f})
'''


class _DefaultProject:
    """مشروع افتراضي لإضاءة tscn عند الاستدعاء بلا إعدادات (الاختبارات القديمة)."""
    def __init__(self):
        from .schemas import Lighting, Atmosphere
        self.lighting, self.atmosphere = Lighting(), Atmosphere()


def export_levels(project, out_path: str, resolution: int = 513, tex_px: int = 2048,
                  progress: Callable[[str, float], None] = lambda s, f: None) -> dict:
    errs = validate_levels(project)
    if errs:
        raise ValueError("؛ ".join(errs))
    if not project.levels:
        raise ValueError("لا توجد مراحل: ارسم مرحلة واحدة على الأقل.")
    n, meta = len(project.levels), []
    lt = godotenv.lighting_for(project, hdri_mod)
    size_max = max(project.world.size_x_m, project.world.size_y_m)
    sky_note = ""
    if project.lighting.hdri and lt["file"] is None:
        sky_note = f"تنبيه: السماء {project.lighting.hdri} غير منزّلة على هذا الجهاز؛ استُعملت سماء افتراضية. نزّلها من تبويب الإضاءة ثم أعد التصدير."
    progress("حساب مواضع النباتات والصخور", 0.0)
    sc_all = scatterdata.compute(project, min(max(project.export.mask_px, 257), 1025))
    sc_meta = []
    pbr_shared, pbr_layers = {}, {}              # خامات PBR المشتركة بين المراحل (تُكتب مرة واحدة)
    pbr_shared, pbr_layers = {}, {}              # خامات PBR المشتركة بين المراحل (تُكتب مرة واحدة)
    mreps = {}                                   # موديل → (سجل، تقرير) لما هو منزَّل وصالح؛ يُحسب مرة قبل كتابة المراحل (التصادم يحتاج أبعاده)
    for sp in project.scatter.species:
        if sp.model and sp.model not in mreps:
            rec = models_mod.record(sp.model)
            try:
                rep = models_mod.ensure_optimized(sp.model, project.lighting.quality) if rec else None
            except Exception:   # noqa: BLE001
                rep = None
            mreps[sp.model] = (rec, rep) if rec and rep else None
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for i, lv in enumerate(project.levels):
            folder = level_folder(i)
            reg = (lv.x_m, lv.y_m, lv.x_m + lv.w_m, lv.y_m + lv.h_m)
            pbr = {}
            data, rep = glb_mod.build_glb(project, resolution, tex_px, jpeg_quality=88, collision=True, region=reg, clip_poly=lv.points, pbr_out=pbr,
                                          progress=lambda s, f, i=i: progress(f"المرحلة {i + 1}/{n}: {s}", (i + f) / n))
            if pbr.get("pt") is not None:
                lf, lrep = terrainmat.level_files(project, pbr["pt"], pbr["region"], pbr["grid_nx"], materials_mod.library(project), f"{ROOT}/{folder}", pbr_shared, ROOT)
                for rel, blob in lf.items():
                    z.writestr(rel, blob)
                pbr_layers[folder] = lrep["layers"]
            mk = rep["markers"]
            if lv.points:
                from .glb import _in_poly
                import numpy as np
                ins = _in_poly(np.array([m["wx"] for m in mk], float), np.array([m["wy"] for m in mk], float), np.asarray(lv.points, float)) if mk else []
                mk = [m for m, ok in zip(mk, ins) if ok]
            z.writestr(f"{ROOT}/{folder}/terrain.glb", data)
            zmin = zmax = 0.0
            # الارتفاع الأوسط لموضع الشمس/اللاعب من تقرير الملف نفسه
            try:
                import struct
                jl = struct.unpack("<I", data[12:16])[0]
                ex = json.loads(data[20:20 + jl])["asset"]["extras"]
                zmin, zmax = ex["z_min_m"], ex["z_max_m"]
            except Exception:  # noqa: BLE001
                pass
            z.writestr(f"{ROOT}/{folder}/{folder}.tscn", tscn(folder, lv.w_m, lv.h_m, (zmin + zmax) / 2, mk, lt, size_max))
            z.writestr(f"{ROOT}/{folder}/level.gd", _GD)
            sc_idx = []
            for r in sc_all:
                if r.pts is None:
                    continue
                a = scatterdata.select(r.pts, reg, lv.points or None)
                cell = scatterdata.CELL_M.get(r.sp.kind, 48.0)
                blob, chunks = scatterdata.pack_chunks(a, cell)
                if not len(a):
                    continue
                nm = scatterdata.slug(r.sp, r.index)
                z.writestr(f"{ROOT}/{folder}/scatter/{nm}.tfs", blob)
                sc_idx.append({"file": f"{nm}.tfs", "id": r.sp.id, "kind": r.sp.kind, "model": r.sp.model, "count": int(len(a)),
                               "scale": [r.sp.scale_min, r.sp.scale_max], "cell_m": cell, "chunks": chunks,
                               **scatterdata.nature_params(project, r.sp.kind), **scatterdata.collider_params(r.sp, (mreps.get(r.sp.model) or (None, None))[1]), **scatterdata.impostor_params(r.sp, (mreps.get(r.sp.model) or (None, None))[1])})
            if sc_idx:
                z.writestr(f"{ROOT}/{folder}/scatter/index.json", json.dumps({
                    "format": "TFSC v1", "quality": project.lighting.quality, "shadows": project.lighting.quality != "low", "wind": bool(project.wind.enabled),
                    "columns": ["x", "y", "z", "yaw_rad", "scale"], "dtype": "float32 little-endian",
                    "header_bytes": 16, "godot_position": "Vector3(x, z, -y)", "rotation": "Y axis = yaw_rad", "species": sc_idx}, ensure_ascii=False, indent=1))
            sc_meta.append(sum(e["count"] for e in sc_idx))
            info = {"folder": folder, "id": lv.id, "name": lv.name or folder, "origin_m": [lv.x_m, lv.y_m], "boundary_m": [(px - lv.x_m, py - lv.y_m) for px, py in lv.points] if lv.points else None, "size_m": [lv.w_m, lv.h_m],
                    "z_min_m": zmin, "z_max_m": zmax, "enemy_spawns": sum(m["kind"] == "enemy" for m in mk), "bosses": sum(m["kind"] == "boss" for m in mk), "vertices": rep["vertices"], "triangles": rep["triangles"], "scatter_instances": sc_meta[-1]}
            z.writestr(f"{ROOT}/{folder}/level.json", json.dumps(info, ensure_ascii=False, indent=2))
            meta.append(info)
        # لا project.godot ولا كاميرا نشطة: المجلد يُدمج في لعبتك مباشرة. كاميرا الطيران اختيارية للمعاينة فقط.
        z.writestr(f"{ROOT}/tools/nature_loader.gd", naturegd.NATURE_GD)
        z.writestr(f"{ROOT}/tools/realism.gd", realism.realism_gd(project.lighting.quality))
        z.writestr(f"{ROOT}/realism.json", json.dumps(realism.report(project.lighting.quality), ensure_ascii=False, indent=1))
        if pbr_shared:
            z.writestr(f"{ROOT}/tools/terrain_pbr.gd", terrainmat.SETUP_GD)
            for rel, blob in pbr_shared.items():
                z.writestr(f"{ROOT}/{rel}", blob)
        for rel, txt in waterfx.files(project).items():
            z.writestr(f"{ROOT}/{rel}", txt)
        for rel, txt in wind_mod.files(project).items():
            z.writestr(f"{ROOT}/{rel}", txt)
        for rel, txt in weather_mod.files(project).items():
            z.writestr(f"{ROOT}/{rel}", txt)
        for rel, txt in audio_mod.files(project).items():
            z.writestr(f"{ROOT}/{rel}", txt)
        for rel, txt in moods_mod.files(project).items():
            z.writestr(f"{ROOT}/{rel}", txt)
        z.writestr(f"{ROOT}/tools/fly_camera.gd", godotenv.FLY_GD)
        z.writestr(f"{ROOT}/tools/FlyCam.tscn", godotenv.FLY_TSCN.replace("{ROOT}", ROOT))
        credits = []
        if lt["file"] is not None:
            z.writestr(f"{ROOT}/sky/{lt['file'].name}", lt["file"].read_bytes())
            credits.append(f"- sky: {lt['hdri']['name']} [polyhaven/{lt['hdri']['id']}] — {lt['hdri']['source_url']} — {', '.join(lt['hdri']['authors']) or 'n/a'}")
        used_models, missing_models = {}, []
        for sp in project.scatter.species:
            if sp.model and sp.model not in used_models:
                if not mreps.get(sp.model):
                    if sp.model not in missing_models:
                        missing_models.append(sp.model)
                    continue
                rec, rep = mreps[sp.model]
                used_models[sp.model] = rep
                z.writestr(f"{ROOT}/nature/{sp.model}/{sp.model}.glb", models_mod.lod_path(sp.model, project.lighting.quality).read_bytes())
                z.writestr(f"{ROOT}/nature/{sp.model}/info.json", json.dumps({"id": sp.model, "kind": rep["kind"], "lods": rep["lods"], "height_m": rep["height_m"], "radius_m": rep["radius_m"], "meshes": "lod0_*, lod1_*, lod2_* داخل الملف"}, ensure_ascii=False, indent=1))
                if models_mod.has_impostor(sp.model):
                    z.writestr(f"{ROOT}/nature/{sp.model}/impostor.png", models_mod.impostor_path(sp.model).read_bytes())
                credits.append(f"- model: {rec['name']} [polyhaven/{rec['id']}] — {rec['source_url']} — {', '.join(rec['authors']) or 'n/a'}")
        if missing_models:
            sky_note = (sky_note + " | " if sky_note else "") + "موديلات غير منزّلة على هذا الجهاز وتخطّاها التصدير: " + ", ".join(missing_models)
        if credits:
            z.writestr(f"{ROOT}/CREDITS.txt", "CREDITS (CC0 1.0 — https://creativecommons.org/publicdomain/zero/1.0/)\n\n" + "\n".join(credits) + f"\n\n{hdri_mod.CREDIT}\n{models_mod.CREDIT}\n")
        z.writestr(f"{ROOT}/world_levels.json", json.dumps({"world_size_m": [project.world.size_x_m, project.world.size_y_m], "levels": meta}, ensure_ascii=False, indent=2))
        z.writestr(f"{ROOT}/README.txt", "الدمج في لعبتك: انسخ مجلد World_Game إلى مشروع Godot الخاص بك (بجوار project.godot) ثم افتح LevelN/LevelN.tscn أو أنشئه (Instance) داخل مشاهدك.\n"
                   "المرحلة تحمل شمسها وبيئتها (WorldEnvironment) وسماءها؛ إن كان في لعبتك بيئة/شمس خاصة فاحذف العقدتين Sun وWorldEnvironment من المرحلة.\n"
                   "لا كاميرا فيها ولا لاعب: استعمل لاعبك، أو للمعاينة فقط اسحب tools/FlyCam.tscn إلى المشهد (زر الفأرة الأيمن + WASD).\n"
                   f"جودة التصدير: {project.lighting.quality}. للمطابقة ضبط المشروع (إعدادات المشروع ← Rendering): {godotenv.quality_profile(project.lighting.quality)['hint']}\n"
                   + (sky_note + "\n" if sky_note else "") +
                   "الرياح: wind/wind_sway.gdshader (اهتزاز الأشجار والأعشاب) وwind/wind_particles.gd (غبار وأوراق تتبع اللاعب) وwind/wind.json بإعداداتك.\n"
                   "كل مرحلة تبدأ من (0,0,0): X شرقاً و -Z شمالاً. موضعها في العالم الواحد في world_levels.json.\n")
    return {"levels": meta, "quality": project.lighting.quality, "sky": lt["hdri"]["id"] if lt["hdri"] else None, "note": sky_note or None, "models": sorted(used_models), "terrain_pbr": pbr_layers}
