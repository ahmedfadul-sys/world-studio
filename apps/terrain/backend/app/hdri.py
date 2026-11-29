"""سماء HDRI للإضاءة: تنزيل من Poly Haven (CC0 فقط) بدقة 1K/2K، وتحليل موضع الشمس فيها.

القواعد نفسها في texlib: مضيف https ضمن القائمة المسموحة، معرّف بنمط صارم، فحص md5، رفض أي ترخيص غير CC0، وحدّ لحجم الملف.
الصورة تُحفظ كما هي (.hdr) فيستعملها Godot مباشرة كـ PanoramaSky والمعاينة كخريطة بيئة؛ ويُحسب اتجاه الشمس فيها
(سمت ° من الشمال شرقاً، وارتفاع °) ليتطابق ضوء الشمس والظل مع السماء بلا ضبط يدوي.

تخطيط Godot لصورة equirectangular (من sky.glsl): u = atan2(x, -z)/2π (mod 1)، v = acos(y)/π. إذن u=0 يواجه الشمال (-Z) وu=0.25 الشرق (+X).
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote

import cv2
import numpy as np

from . import texlib
from .texlib import TexError, _get, _md5_ok, check_id, is_cc0, make_client

API = "https://api.polyhaven.com"
CREDIT = "HDRI sky by Poly Haven (polyhaven.com) — CC0"
RES_OK = ("1k", "2k")
MAX_HDRI_BYTES = 28 * 1024 * 1024
_list_cache: Optional[tuple] = None
_locks: dict = {}


def hdri_root() -> Path:
    p = texlib.data_root().parent / "hdri"
    p.mkdir(parents=True, exist_ok=True)
    return p


def check_res(res: str) -> str:
    if res not in RES_OK:
        raise TexError("دقة السماء المسموحة: 1k أو 2k")
    return res


def pack_dir(aid: str, res: str) -> Path:
    return hdri_root() / check_id(aid) / check_res(res)


# ───────────────────────── تحليل الشمس ─────────────────────────
def analyze(img: np.ndarray) -> dict:
    """img: float32 (h,w,3) BGR خطي. يعيد موضع أسطع نقطة في النصف العلوي كشمس، وهل توجد شمس حقيقية (ذروة حادة)."""
    h, w = img.shape[:2]
    lum = 0.0722 * img[..., 0] + 0.7152 * img[..., 1] + 0.2126 * img[..., 2]
    lum = np.nan_to_num(lum, nan=0.0, posinf=0.0, neginf=0.0)
    small = cv2.resize(lum, (256, 128), interpolation=cv2.INTER_AREA)
    # الشمس تحت الأفق لا تُعدّ: نتجاهل الصفوف تحت خط الأفق بقليل
    sm = cv2.GaussianBlur(small, (0, 0), 1.5)
    sm[66:, :] = 0
    iy, ix = np.unravel_index(int(np.argmax(sm)), sm.shape)
    # تحسين الموضع بمركز ثقل البكسلات الساطعة حول الذروة في الصورة الأصلية
    cy, cx = int((iy + 0.5) / 128 * h), int((ix + 0.5) / 256 * w)
    r = max(3, w // 128)
    ys, xs = np.mgrid[max(0, cy - r):min(h, cy + r + 1), max(0, cx - r):min(w, cx + r + 1)]
    win = lum[ys, xs]
    wgt = np.where(win >= 0.5 * win.max(), win, 0.0)
    if wgt.sum() <= 0:
        wgt = np.ones_like(win)
    py, px = float((ys * wgt).sum() / wgt.sum()), float((xs * wgt).sum() / wgt.sum())
    u, v = (px + 0.5) / w, (py + 0.5) / h
    az = (u * 360.0) % 360.0
    el = 90.0 - v * 180.0
    mean = float(lum[: h // 2].mean()) + 1e-6
    peak = float(win.max())
    ratio = peak / mean
    col = img[ys, xs].reshape(-1, 3)[wgt.reshape(-1) > 0].mean(axis=0)[::-1]       # RGB
    col = col / max(float(col.max()), 1e-6)
    return {"sun_azimuth": round(az, 2), "sun_elevation": round(max(0.0, el), 2), "sun_ratio": round(ratio, 1),
            "has_sun": bool(ratio > 25 and el > 2), "sun_color": [round(float(c), 3) for c in col],
            "mean_luminance": round(mean, 4)}


# ───────────────────────── Poly Haven ─────────────────────────
def search(q: str, limit: int = 24) -> List[dict]:
    global _list_cache
    now = time.time()
    with make_client() as c:
        if _list_cache is None or now - _list_cache[0] > 600:
            _list_cache = (now, _get(c, f"{API}/assets?type=hdris"))
    words = [w for w in re.split(r"[\s,]+", (q or "").lower()) if w]
    out = []
    for aid, a in _list_cache[1].items():
        if not texlib.ID_RE.fullmatch(aid):
            continue
        hay = " ".join([aid, str(a.get("name", "")), " ".join(a.get("categories", []) or []), " ".join(a.get("tags", []) or [])]).lower()
        if all(w in hay for w in words):
            out.append({"id": aid, "name": a.get("name") or aid, "categories": list(a.get("categories", []) or []),
                        "thumb": f"https://cdn.polyhaven.com/asset_img/thumbs/{quote(aid)}.png?width=256&height=128",
                        "page": f"https://polyhaven.com/a/{aid}"})
    out.sort(key=lambda h: (not all(w in h["id"].lower() for w in words), h["id"]))
    return out[: max(1, min(int(limit), 60))]


def fetch(aid: str, res: str = "1k") -> dict:
    """ينزّل السماء إلى الكاش (إن لم تكن موجودة) ويعيد وصفها وموضع الشمس. آمن للاستدعاء المتكرر."""
    check_id(aid)
    check_res(res)
    dest = pack_dir(aid, res)
    with _locks.setdefault(f"{aid}/{res}", threading.Lock()):
        src = dest / "source.json"
        if src.is_file():
            return {**json.loads(src.read_text("utf-8")), "cached": True}
        with make_client() as c:
            info = _get(c, f"{API}/info/{quote(aid)}")
            lic = info.get("license") if isinstance(info, dict) else None
            if lic is not None and not is_cc0(lic):
                raise TexError(f"الترخيص المعلن ({lic}) ليس CC0 — رُفضت السماء")
            files = _get(c, f"{API}/files/{quote(aid)}")
            node = ((files.get("hdri") or {}).get(res) or {}).get("hdr") or {}
            if not isinstance(node, dict) or not node.get("url"):
                raise TexError(f"لا يتوفر ملف HDR بدقة {res} لهذه السماء")
            data = _get(c, node["url"], binary=True, limit=MAX_HDRI_BYTES)
        if not _md5_ok(data, node.get("md5")):
            raise TexError("فشل التحقق من سلامة ملف السماء (md5)")
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
        if img is None or img.ndim != 3 or img.shape[2] < 3:
            raise TexError("ملف السماء ليس صورة HDR صالحة")
        h, w = img.shape[:2]
        if w != 2 * h or w > 2048:
            raise TexError(f"أبعاد السماء غير متوقعة ({w}×{h})")
        sun = analyze(img[..., :3].astype(np.float32))
        authors = list((info.get("authors") or {}).keys()) if isinstance(info.get("authors"), dict) else []
        rec = {"id": aid, "name": (info.get("name") if isinstance(info, dict) else None) or aid, "authors": authors, "resolution": res,
               "file": f"{aid}_{res}.hdr", "license": texlib.LICENSE_ID, "credit": CREDIT, "source_url": f"https://polyhaven.com/a/{aid}",
               "fetched_at": time.strftime("%Y-%m-%d"), **sun}
        tmp = dest.with_name(dest.name + ".part")
        tmp.mkdir(parents=True, exist_ok=True)
        try:
            (tmp / rec["file"]).write_bytes(data)
            (tmp / "source.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), "utf-8")
            if dest.exists():
                for f in dest.iterdir():
                    f.unlink()
                dest.rmdir()
            tmp.rename(dest)
        except Exception:
            for f in tmp.iterdir():
                f.unlink()
            tmp.rmdir()
            raise
        return {**rec, "cached": False}


def record(aid: str, res: str) -> Optional[dict]:
    src = pack_dir(aid, res) / "source.json"
    return json.loads(src.read_text("utf-8")) if src.is_file() else None


def file_path(aid: str, res: str) -> Path:
    rec = record(aid, res)
    if not rec:
        raise TexError("السماء غير منزّلة بعد")
    return pack_dir(aid, res) / rec["file"]


def cached() -> List[dict]:
    out = []
    for src in sorted(hdri_root().glob("*/*/source.json")):
        try:
            out.append(json.loads(src.read_text("utf-8")))
        except (OSError, ValueError):
            continue
    return out
