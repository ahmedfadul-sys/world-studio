"""مكتبة موديلات الطبيعة (أشجار، صخور، نباتات…): تنزيل glTF بدقة 1K من Poly Haven (CC0 فقط) ثم تحسينها (optimize.py).

القواعد نفسها في texlib/hdri: https على مضيف مسموح، معرّفات صارمة، فحص md5، رفض أي ترخيص غير CC0،
وحدود لحجم الملفات. مسارات الملفات المرافقة (textures/*.jpg، *.bin) تُفحص بنمط صارم ولا تخرج من مجلد الأصل.
الأصل الخام يُحفظ مرة واحدة، والناتج المحسَّن يُحفظ لكل مستوى جودة (low/medium/high).
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote

from . import texlib
from .texlib import TexError, _get, _md5_ok, check_id, is_cc0, make_client

API = "https://api.polyhaven.com"
CREDIT = "Models by Poly Haven (polyhaven.com) — CC0"
MAX_FILE = 40 * 1024 * 1024
MAX_TOTAL = 120 * 1024 * 1024
REL_RE = re.compile(r"^[A-Za-z0-9_\-./ ]{1,160}$")
QUALITIES = ("low", "medium", "high")
_list_cache: Optional[tuple] = None
_locks: dict = {}


def models_root() -> Path:
    p = texlib.data_root().parent / "models"
    p.mkdir(parents=True, exist_ok=True)
    return p


def pack_dir(aid: str) -> Path:
    return models_root() / check_id(aid)


def safe_rel(rel: str) -> str:
    if not isinstance(rel, str) or not REL_RE.fullmatch(rel) or rel.startswith("/") or any(p in ("..", "") for p in rel.split("/")):
        raise TexError("مسار ملف مرافق غير آمن")
    return rel


def kind_of(categories, tags=()) -> str:
    hay = " ".join(list(categories or []) + list(tags or [])).lower()
    if "tree" in hay or "trunk" in hay or "stump" in hay or "log" in hay:
        return "tree"
    if "rock" in hay or "stone" in hay or "boulder" in hay or "cliff" in hay:
        return "rock"
    if "grass" in hay or "plant" in hay or "bush" in hay or "shrub" in hay or "flower" in hay or "fern" in hay or "weed" in hay or "cactus" in hay:
        return "plant"
    return "other"


def search(q: str, category: str = "", limit: int = 24) -> List[dict]:
    global _list_cache
    now = time.time()
    with make_client() as c:
        if _list_cache is None or now - _list_cache[0] > 600:
            _list_cache = (now, _get(c, f"{API}/assets?type=models"))
    words = [w for w in re.split(r"[\s,]+", (q or "").lower()) if w]
    cat = (category or "").strip().lower()
    out = []
    for aid, a in _list_cache[1].items():
        if not texlib.ID_RE.fullmatch(aid):
            continue
        cats, tags = list(a.get("categories", []) or []), list(a.get("tags", []) or [])
        hay = " ".join([aid, str(a.get("name", "")), " ".join(cats), " ".join(tags)]).lower()
        if cat and cat not in " ".join(cats + tags).lower():
            continue
        if all(w in hay for w in words):
            out.append({"id": aid, "name": a.get("name") or aid, "categories": cats, "kind": kind_of(cats, tags),
                        "thumb": f"https://cdn.polyhaven.com/asset_img/thumbs/{quote(aid)}.png?width=256&height=256", "page": f"https://polyhaven.com/a/{aid}"})
    out.sort(key=lambda h: (not all(w in h["id"].lower() for w in words), h["id"]))
    return out[: max(1, min(int(limit), 60))]


def fetch(aid: str) -> dict:
    """ينزّل الأصل الخام (glTF 1K + خاماته) إلى الكاش إن لم يكن موجوداً، ويعيد وصفه. آمن للاستدعاء المتكرر."""
    check_id(aid)
    dest = pack_dir(aid)
    with _locks.setdefault(aid, threading.Lock()):
        src = dest / "source.json"
        if src.is_file():
            return {**json.loads(src.read_text("utf-8")), "cached": True}
        with make_client() as c:
            info = _get(c, f"{API}/info/{quote(aid)}")
            lic = info.get("license") if isinstance(info, dict) else None
            if lic is not None and not is_cc0(lic):
                raise TexError(f"الترخيص المعلن ({lic}) ليس CC0 — رُفض الموديل")
            files = _get(c, f"{API}/files/{quote(aid)}")
            node = ((files.get("gltf") or {}).get("1k") or {}).get("gltf") or {}
            if not isinstance(node, dict) or not node.get("url"):
                raise TexError("لا يتوفر هذا الموديل بصيغة glTF بدقة 1K")
            tmp = dest.with_name(dest.name + ".part")
            if tmp.exists():
                shutil.rmtree(tmp)
            (tmp / "raw").mkdir(parents=True)
            total = 0
            try:
                jobs = [("model.gltf", node)] + [(safe_rel(k), v) for k, v in (node.get("include") or {}).items()]
                for rel, f in jobs:
                    if not isinstance(f, dict) or not f.get("url"):
                        raise TexError("ملف مرافق بلا عنوان")
                    data = _get(c, f["url"], binary=True, limit=MAX_FILE)
                    total += len(data)
                    if total > MAX_TOTAL:
                        raise TexError("حجم الموديل أكبر من الحد المسموح")
                    if not _md5_ok(data, f.get("md5")):
                        raise TexError(f"فشل التحقق من سلامة {rel} (md5)")
                    p = tmp / "raw" / rel
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(data)
                cats, tags = list(info.get("categories", []) or []), list(info.get("tags", []) or [])
                authors = list((info.get("authors") or {}).keys()) if isinstance(info.get("authors"), dict) else []
                rec = {"id": aid, "name": info.get("name") or aid, "authors": authors, "categories": cats, "kind": kind_of(cats, tags),
                       "license": texlib.LICENSE_ID, "credit": CREDIT, "source_url": f"https://polyhaven.com/a/{aid}", "fetched_at": time.strftime("%Y-%m-%d"), "raw_bytes": total}
                (tmp / "source.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), "utf-8")
                if dest.exists():
                    shutil.rmtree(dest)
                tmp.rename(dest)
            except Exception:
                shutil.rmtree(tmp, ignore_errors=True)
                raise
        return {**rec, "cached": False}


def record(aid: str) -> Optional[dict]:
    src = pack_dir(aid) / "source.json"
    return json.loads(src.read_text("utf-8")) if src.is_file() else None


def lod_path(aid: str, quality: str) -> Path:
    if quality not in QUALITIES:
        raise TexError("جودة غير معروفة")
    return pack_dir(aid) / f"model_{quality}.glb"


MAX_IMPOSTOR = 2 * 1024 * 1024


def impostor_path(aid: str) -> Path:
    return pack_dir(aid) / "impostor.png"


def save_impostor(aid: str, data: bytes) -> dict:
    """صورة شجرة بعيدة (Billboard) ترسمها الواجهة من LOD0: PNG بشفافية، أبعادها محدودة. تُتحقق قبل الحفظ."""
    from io import BytesIO
    from PIL import Image
    if not record(aid):
        raise TexError("الموديل غير منزَّل")
    if not data or len(data) > MAX_IMPOSTOR:
        raise TexError("حجم الصورة غير مقبول")
    try:
        im = Image.open(BytesIO(data)); im.load()
    except Exception as e:  # noqa: BLE001
        raise TexError("ملف صورة غير صالح") from e
    if im.format != "PNG" or max(im.size) > 1024 or min(im.size) < 16:
        raise TexError("المطلوب PNG بين 16 و1024 بكسل")
    out = im.convert("RGBA")
    buf = BytesIO(); out.save(buf, "PNG", optimize=True)
    p = impostor_path(aid)
    tmp = p.with_suffix(".part")
    tmp.write_bytes(buf.getvalue()); tmp.replace(p)
    return {"width_px": out.width, "height_px": out.height}


def has_impostor(aid: str) -> bool:
    return impostor_path(aid).is_file()


def report_path(aid: str, quality: str) -> Path:
    return pack_dir(aid) / f"model_{quality}.json"


def ensure_optimized(aid: str, quality: str, kind: Optional[str] = None) -> dict:
    """يحسّن الأصل (إن لم يُحسَّن لهذه الجودة) ويعيد تقريره. يحتاج أن يكون منزّلاً."""
    from . import optimize
    rec = record(aid)
    if not rec:
        raise TexError("الموديل غير منزّل بعد")
    rp = report_path(aid, quality)
    with _locks.setdefault(aid + ":opt", threading.Lock()):
        if rp.is_file() and lod_path(aid, quality).is_file():
            return json.loads(rp.read_text("utf-8"))
        rep = optimize.optimize_gltf(pack_dir(aid) / "raw" / "model.gltf", lod_path(aid, quality), kind or rec["kind"], quality)
        rp.write_text(json.dumps(rep, indent=1), "utf-8")
        return rep


def cached() -> List[dict]:
    out = []
    for src in sorted(models_root().glob("*/source.json")):
        try:
            out.append(json.loads(src.read_text("utf-8")))
        except (OSError, ValueError):
            continue
    return out
