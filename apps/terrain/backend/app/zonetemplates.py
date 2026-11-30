"""قوالب المناطق: بنقرة واحدة تضبط منطقة (مواد + كثافة + حدود الميل/الارتفاع) وتقترح أنواع النثر المناسبة لها.

القالب = وصف بيانات فقط. المواد مدمجة (grass, mud, rock, snow, sand, forest_floor, gravel) فتعمل فوراً؛ ومن حزم Poly Haven/ambientCG المنزّلة
تُستبدل خامتها تلقائياً بنفس الاسم عبر نظام الخامات. كل أنواع القالب تأخذ كثافتها من طبقة المنطقة نفسها.
"""
from __future__ import annotations
from typing import Dict, List

TEMPLATES: List[Dict] = [
    {"id": "plains", "label": "سهول", "hint": "عشب مع بقع طين وأشجار متناثرة",
     "zone": {"layer": "grass", "density": 0.9, "falloff_m": 60, "max_slope_deg": 28, "patchiness": 0.45, "min_elev_m": None, "max_elev_m": None,
              "mat_main": "grass", "mat_second": "mud", "second_amount": 0.3, "second_scale_m": 45},
     "species": [
         {"key": "grass", "name": "عشب", "kind": "grass", "min_dist_m": 0.9, "scale": [0.8, 1.3], "max_slope_deg": 30, "max_count": 60000, "search": "grass"},
         {"key": "shrub", "name": "شجيرات", "kind": "bush", "min_dist_m": 7, "scale": [0.8, 1.4], "max_slope_deg": 30, "max_count": 6000, "search": "shrub"},
         {"key": "tree", "name": "أشجار متناثرة", "kind": "tree", "min_dist_m": 30, "scale": [0.85, 1.25], "max_slope_deg": 20, "max_count": 1500, "search": "tree"}]},
    {"id": "forest", "label": "غابة", "hint": "أرضية غابة داكنة وأشجار كثيفة",
     "zone": {"layer": "forest", "density": 0.95, "falloff_m": 50, "max_slope_deg": 38, "patchiness": 0.3, "min_elev_m": None, "max_elev_m": None,
              "mat_main": "forest_floor", "mat_second": "mud", "second_amount": 0.2, "second_scale_m": 30},
     "species": [
         {"key": "tree", "name": "أشجار الغابة", "kind": "tree", "min_dist_m": 7, "scale": [0.8, 1.4], "max_slope_deg": 38, "max_count": 8000, "search": "tree"},
         {"key": "fern", "name": "نباتات أرضية", "kind": "bush", "min_dist_m": 2.5, "scale": [0.7, 1.3], "max_slope_deg": 38, "max_count": 12000, "search": "fern"},
         {"key": "rock", "name": "صخور متناثرة", "kind": "rock", "min_dist_m": 20, "scale": [0.6, 1.8], "max_slope_deg": 55, "max_count": 800, "search": "rock"}]},
    {"id": "mountain", "label": "جبال صخرية", "hint": "صخر وحصى وصخور كبيرة",
     "zone": {"layer": "rocks", "density": 0.9, "falloff_m": 80, "max_slope_deg": 90, "patchiness": 0.35, "min_elev_m": None, "max_elev_m": None,
              "mat_main": "rock", "mat_second": "gravel", "second_amount": 0.3, "second_scale_m": 35},
     "species": [
         {"key": "boulder", "name": "صخور كبيرة", "kind": "rock", "min_dist_m": 14, "scale": [1.2, 3.5], "max_slope_deg": 70, "max_count": 1500, "search": "boulder"},
         {"key": "rock", "name": "حجارة", "kind": "rock", "min_dist_m": 3, "scale": [0.4, 1.2], "max_slope_deg": 60, "max_count": 8000, "search": "rock"}]},
    {"id": "snow", "label": "أراضٍ ثلجية", "hint": "ثلج مع صخور بارزة",
     "zone": {"layer": "rocks", "density": 0.8, "falloff_m": 100, "max_slope_deg": 80, "patchiness": 0.4, "min_elev_m": None, "max_elev_m": None,
              "mat_main": "snow", "mat_second": "rock", "second_amount": 0.22, "second_scale_m": 30},
     "species": [
         {"key": "rock", "name": "صخور في الثلج", "kind": "rock", "min_dist_m": 9, "scale": [0.8, 2.4], "max_slope_deg": 65, "max_count": 1500, "search": "rock"},
         {"key": "dead", "name": "شجيرات جافة", "kind": "bush", "min_dist_m": 12, "scale": [0.6, 1.1], "max_slope_deg": 35, "max_count": 800, "search": "dead"}]},
    {"id": "desert", "label": "صحراء", "hint": "رمل وحصى وصخور وشجيرات جافة",
     "zone": {"layer": "rocks", "density": 0.7, "falloff_m": 80, "max_slope_deg": 60, "patchiness": 0.5, "min_elev_m": None, "max_elev_m": None,
              "mat_main": "sand", "mat_second": "gravel", "second_amount": 0.2, "second_scale_m": 50},
     "species": [
         {"key": "rock", "name": "صخور", "kind": "rock", "min_dist_m": 18, "scale": [0.6, 2.0], "max_slope_deg": 55, "max_count": 1200, "search": "rock"},
         {"key": "dry", "name": "شجيرات صحراوية", "kind": "bush", "min_dist_m": 14, "scale": [0.6, 1.2], "max_slope_deg": 25, "max_count": 1500, "search": "cactus"}]},
    {"id": "wetland", "label": "أرض رطبة", "hint": "طين وعشب وقصب",
     "zone": {"layer": "reeds", "density": 0.9, "falloff_m": 40, "max_slope_deg": 12, "patchiness": 0.4, "min_elev_m": None, "max_elev_m": None,
              "mat_main": "mud", "mat_second": "grass", "second_amount": 0.45, "second_scale_m": 25},
     "species": [
         {"key": "reed", "name": "قصب", "kind": "grass", "min_dist_m": 1.2, "scale": [0.9, 1.6], "max_slope_deg": 15, "max_count": 20000, "search": "reed"}]},
]


def get(tid: str):
    return next((t for t in TEMPLATES if t["id"] == tid), None)


def pick_model(kind: str, search: str, cached: List[dict]):
    """أنسب موديل منزَّل لنوع النثر: يطابق الصنف أولاً ثم كلمة البحث في الاسم. لا يوجد → None (يبقى شكلاً بديلاً حتى تنزّل واحداً)."""
    want = {"tree": "tree", "rock": "rock", "bush": "plant", "grass": "plant", "prop": "other"}.get(kind, "other")
    pool = [c for c in cached if c.get("kind") == want]
    if not pool:
        return None
    hit = [c for c in pool if search and search.lower() in (c.get("name", "") + " " + c.get("id", "")).lower()]
    return (hit or pool)[0]["id"]
