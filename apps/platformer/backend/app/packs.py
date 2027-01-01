"""خامات Poly Haven/ambientCG (CC0) للمنصة: مراجع `cc0:<مصدر>/<معرّف>` ← ملفات PBR في الكاش."""
from __future__ import annotations
import os
from pathlib import Path
from typing import Optional
from . import texlib

_IMG = (".jpg", ".jpeg", ".png", ".webp")
_KEYS = {"albedo": ("_color", "_diff", "albedo", "basecolor"), "normal": ("_nor_gl", "normalgl", "_normal"), "rough": ("_rough",)}
_REJECT = {"normal": ("_nor_dx", "normaldx")}


def folder(ref: Optional[str]) -> Optional[Path]:
    """مجلد الحزمة إن كانت منزَّلة (أو موجودة في كاش قديم)، وإلا None."""
    if not ref:
        return None
    r = texlib.resolve_pack(ref)
    if r and r != ref and Path(r).is_dir():
        return Path(r)
    return None


def find(ref: Optional[str], kind: str) -> Optional[Path]:
    d = folder(ref)
    if not d:
        return None
    for f in sorted(os.listdir(d)):
        stem, ext = os.path.splitext(f.lower())
        if ext in _IMG and any(k in stem for k in _KEYS[kind]) and not any(x in stem for x in _REJECT.get(kind, ())):
            return d / f
    return None
