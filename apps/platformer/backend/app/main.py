from __future__ import annotations
import threading
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
import re
from fastapi.responses import FileResponse
from . import build as build_mod, export as export_mod, packs, presets, savefile, texlib, textures
from .schemas import Stage

app = FastAPI(title="Platformer Studio")
_LOCK = threading.Lock()


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/themes")
def themes():
    return [{"id": k, "label": v["label"]} for k, v in presets.THEMES.items()]


@app.get("/api/sample")
def sample():
    return presets.sample_stage().model_dump()


@app.get("/api/sample_spline")
def sample_spline():
    return presets.sample_spline().model_dump()


@app.post("/api/to_points")
def to_points(stage: Stage):
    if stage.mode != "pieces" or not stage.pieces:
        raise HTTPException(422, "لا توجد قطع لتحويلها")
    return presets.pieces_to_points(stage).model_dump()


@app.post("/api/autobridges")
def autobridges(stage: Stage):
    return presets.autobridges(stage).model_dump()


@app.post("/api/theme/{theme}")
def theme(theme: str, stage: Stage):
    if theme not in presets.THEMES:
        raise HTTPException(404, "قالب غير معروف")
    return presets.apply_theme(stage, theme).model_dump()


@app.post("/api/preview")
def preview(stage: Stage):
    with _LOCK:
        return build_mod.preview_payload(stage)


@app.post("/api/export")
def export(stage: Stage):
    try:
        data = export_mod.export_zip(stage)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{stage.name}.zip"'})


@app.get("/api/texture")
def texture(surface: str, a: str = "#888888", b: str = "#cccccc"):
    if surface not in ("checker", "stripes", "grass", "stone", "sand", "wood", "metal", "ice", "plain") or len(a) != 7 or len(b) != 7:
        raise HTTPException(422, "خامة غير صالحة")
    try:
        int(a[1:], 16); int(b[1:], 16)
    except ValueError:
        raise HTTPException(422, "لون غير صالح")
    return Response(textures.png(surface, a.lower(), b.lower()), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.post("/api/save/pick")
def save_pick(req: dict):
    return savefile.pick(str(req.get("name") or "file"))


@app.post("/api/save/write")
async def save_write(request: Request, token: str = Query(...)):
    try:
        p = savefile.write(token, await request.body())
    except KeyError as e:
        raise HTTPException(400, str(e))
    return {"path": str(p)}


# ───────────── خامات واقعية CC0 (Poly Haven / ambientCG) ─────────────
def _tex_call(fn, *a):
    try:
        return fn(*a)
    except texlib.TexError as e:
        raise HTTPException(422, detail=str(e))


@app.get("/api/textures/providers")
def tex_providers():
    return [{"id": k, "title": v.title, "credit": v.credit, "license": texlib.LICENSE_ID, "resolution": texlib.RESOLUTION} for k, v in texlib.PROVIDERS.items()]


@app.get("/api/textures/search")
def tex_search(provider: str, q: str = "", limit: int = 24):
    return {"results": _tex_call(texlib.search, provider, q, limit)}


@app.post("/api/textures/fetch")
def tex_fetch(req: dict):
    r = _tex_call(texlib.fetch, str(req.get("provider", "")), str(req.get("asset_id", "")))
    return {**r, "ref": texlib.make_ref(r["provider"], r["id"])}


@app.get("/api/textures/cache")
def tex_cache():
    return {"items": [{**i, "ref": texlib.make_ref(i["provider"], i["id"])} for i in texlib.cached()], **texlib.diagnostics()}


@app.get("/api/pack/{provider}/{asset_id}/{kind}")
def pack_map(provider: str, asset_id: str, kind: str):
    """خريطة PBR (albedo/normal/rough) لمعاينة المتصفح."""
    if kind not in ("albedo", "normal", "rough"):
        raise HTTPException(404, "نوع غير معروف")
    f = packs.find(_tex_call(texlib.make_ref, provider, asset_id), kind)
    if not f:
        raise HTTPException(404, "الخامة غير منزَّلة على هذا الجهاز")
    return FileResponse(f, headers={"Cache-Control": "public, max-age=3600"})


_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="ui")
else:
    print("\nمنصات ثلاثية: لا توجد واجهة مبنية. شغّل: cd frontend && npm install && npm run build\n")
