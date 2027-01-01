"""نموذج بيانات مرحلة المنصات: مسار من قطع (مستقيم/قوس/منحدر/حلقة/فجوة) + أنماط سطح + خلفية + علامات."""
from __future__ import annotations
import re
from typing import Annotated, Literal, Optional
from pydantic import BaseModel, Field, field_validator

Hex = str
SURFACES = ("checker", "stripes", "grass", "stone", "sand", "wood", "metal", "ice", "plain")
DECOR_KINDS = ("tree", "palm", "bush", "rock", "mountain", "hill", "cloud", "pillar")


Pack = Annotated[Optional[str], Field(default=None, pattern=r"^cc0:[a-z0-9]+/[A-Za-z0-9_\-]{1,80}$")]


def _hex(v: str) -> str:
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", v or ""):
        raise ValueError("اللون يجب أن يكون #RRGGBB")
    return v.lower()


class Style(BaseModel):
    surface: Literal["checker", "stripes", "grass", "stone", "sand", "wood", "metal", "ice", "plain"] = "checker"
    color_a: Hex = "#7a4a24"
    color_b: Hex = "#c79a5b"
    pack: Pack = None                                      # خامة واقعية CC0 (Poly Haven) بدل الإجرائية
    tile_m: float = Field(2.0, ge=0.25, le=40)
    lip_width_m: float = Field(0.7, ge=0, le=6)           # حافة عشب/حجر على جانبي السطح
    lip_surface: Literal["checker", "stripes", "grass", "stone", "sand", "wood", "metal", "ice", "plain"] = "grass"
    lip_pack: Pack = None
    lip_color_a: Hex = "#3f9a2e"
    lip_color_b: Hex = "#62c04a"
    wall_surface: Literal["checker", "stripes", "grass", "stone", "sand", "wood", "metal", "ice", "plain"] = "checker"
    wall_pack: Pack = None
    wall_color_a: Hex = "#5a3519"
    wall_color_b: Hex = "#7d5128"
    wall_depth_m: float = Field(3.0, ge=0, le=40)          # سُمك الأرض تحت السطح (الجدار الجانبي)
    rail_height_m: float = Field(0.0, ge=0, le=6)
    rail_color: Hex = "#c8ccd4"
    roughness: float = Field(0.9, ge=0, le=1)

    @field_validator("color_a", "color_b", "lip_color_a", "lip_color_b", "wall_color_a", "wall_color_b", "rail_color")
    @classmethod
    def _c(cls, v):
        return _hex(v)


class Piece(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    name: str = Field("", max_length=60)
    kind: Literal["straight", "arc", "slope", "loop", "gap"] = "straight"
    length_m: float = Field(20, ge=0.5, le=2000)           # مستقيم/منحدر/فجوة
    radius_m: float = Field(15, ge=1, le=2000)             # قوس/حلقة
    angle_deg: float = Field(90, ge=-720, le=720)          # قوس: + يسار، − يمين
    pitch_deg: float = Field(0, ge=-89, le=89)             # تغيّر الميل على طول القطعة (+ صعود)
    shift_m: float = Field(0, ge=-200, le=200)             # حلقة: الإزاحة الجانبية (0 = تلقائي)، + يمين
    ease: bool | None = None                               # تنعيم بداية/نهاية الانحناء (تلقائي: منحدر نعم، قوس لا)
    width_m: float = Field(8, ge=1, le=200)
    width_end_m: float | None = Field(None, ge=1, le=200)
    bank_deg: float = Field(0, ge=-60, le=60)              # ميلان جانبي أقصى (يُرفع ويُخفض داخل القطعة)
    style: str = "main"


class Point(BaseModel):
    """نقطة تحكم في مسار مرسوم (وضع الرسم): x,z على المستوى الأفقي (م)، y الارتفاع. المنحنى ناعم يمر بالنقاط."""
    id: str = Field(..., min_length=1, max_length=40)
    name: str = Field("", max_length=60)
    x: float = Field(0, ge=-50000, le=50000)
    z: float = Field(0, ge=-50000, le=50000)
    y: float = Field(0, ge=-2000, le=5000)
    width_m: float = Field(10, ge=1, le=200)
    bank_deg: float = Field(0, ge=-60, le=60)
    style: str = "main"                                    # نمط المقطع الممتد من هذه النقطة إلى التالية
    gap_after: bool = False                                # فجوة (بلا سطح) بين هذه النقطة والتالية
    loop: bool = False                                     # حلقة رأسية كاملة عند هذه النقطة (يستمر المسار بعدها بنفس الاتجاه مزاحاً جانبياً)
    loop_radius_m: float = Field(12, ge=3, le=200)
    loop_shift_m: float = Field(0, ge=-200, le=200)        # 0 = تلقائي (1.3 × العرض نحو اليمين)
    loop_style: str = ""                                   # فارغ = نمط النقطة نفسه


class Marker(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    kind: Literal["start", "goal", "checkpoint", "spring", "ring", "enemy", "hazard", "item"] = "checkpoint"
    piece: str
    t: float = Field(0.5, ge=0, le=1)
    lateral_m: float = Field(0, ge=-200, le=200)
    up_m: float = Field(0, ge=-50, le=200)
    label: str = Field("", max_length=60)


class Zone(BaseModel):
    """منطقة لعب على المسار من مسافة s0 إلى s1 (متر على امتداد المسار). تتوزع عناصرها تلقائياً وتُصدَّر عقداً + حجم Area3D."""
    id: str = Field(..., min_length=1, max_length=40)
    kind: Literal["enemy", "ring", "hazard", "spring", "item", "checkpoint"] = "enemy"
    s0_m: float = Field(0, ge=0)
    s1_m: float = Field(30, ge=0)
    label: str = Field("", max_length=60)
    enemy_type: str = Field("", max_length=40)                 # اسم نوع العدو في لعبتك (يُصدَّر كما هو)
    count: int = Field(4, ge=1, le=200)
    pattern: Literal["line", "random", "zigzag", "arc", "patrol"] = "line"
    spread_m: float = Field(0, ge=0, le=100)                   # نصف عرض التوزيع الجانبي
    up_m: float = Field(0, ge=-50, le=200)
    arc_height_m: float = Field(4, ge=0, le=100)               # ارتفاع قوس النمط arc
    patrol_m: float = Field(8, ge=0, le=100)                   # مدى الدورية (نمط patrol)
    height_m: float = Field(6, ge=1, le=100)                   # ارتفاع حجم المنطقة (Area3D)
    seed: int = Field(1, ge=1, le=9999)


class DecorLayer(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    kind: Literal["tree", "palm", "bush", "rock", "mountain", "hill", "cloud", "pillar"] = "tree"
    side: Literal["both", "left", "right", "around"] = "both"
    dist_min_m: float = Field(12, ge=0, le=3000)
    dist_max_m: float = Field(80, ge=1, le=4000)
    count: int = Field(60, ge=0, le=400)
    height_m: float = Field(8, ge=0.2, le=600)
    size_min: float = Field(0.8, ge=0.1, le=5)
    size_max: float = Field(1.3, ge=0.1, le=5)
    color: Hex = "#2f8f3a"
    color2: Hex = "#58c04e"
    anchor: Literal["ground", "track", "sky"] = "ground"
    y_offset_m: float = Field(0, ge=-500, le=1000)
    seed: int = 1

    @field_validator("color", "color2")
    @classmethod
    def _c(cls, v):
        return _hex(v)


class Ground(BaseModel):
    kind: Literal["none", "ground", "sea"] = "sea"
    surface: Literal["checker", "stripes", "grass", "stone", "sand", "wood", "metal", "ice", "plain"] = "plain"
    color_a: Hex = "#1f78b4"
    color_b: Hex = "#3b9ad0"
    pack: Pack = None
    tile_m: float = Field(8.0, ge=0.5, le=200)
    level_m: float | None = None                           # None = تلقائي (تحت أخفض نقطة في المسار)
    margin_m: float = Field(1000, ge=50, le=4000)
    alpha: float = Field(0.92, ge=0.1, le=1)

    @field_validator("color_a", "color_b")
    @classmethod
    def _c(cls, v):
        return _hex(v)


class Sky(BaseModel):
    top: Hex = "#3c7fd8"
    horizon: Hex = "#bfe3f5"
    fog_color: Hex = "#bfe3f5"
    fog_density: float = Field(0.0016, ge=0, le=0.03)
    sun_elevation_deg: float = Field(48, ge=2, le=90)
    sun_azimuth_deg: float = Field(215, ge=0, le=360)
    sun_color: Hex = "#fff1d6"
    sun_energy: float = Field(1.15, ge=0, le=4)
    ambient: float = Field(0.8, ge=0, le=3)

    @field_validator("top", "horizon", "fog_color", "sun_color")
    @classmethod
    def _c(cls, v):
        return _hex(v)


class Stage(BaseModel):
    name: str = Field("Stage1", min_length=1, max_length=40)
    mode: Literal["pieces", "spline"] = "pieces"           # pieces: تركيب بالقطع، spline: مسار مرسوم بنقاط
    pieces: list[Piece] = Field(default_factory=list, max_length=400)
    points: list[Point] = Field(default_factory=list, max_length=600)
    closed: bool = False                                   # (وضع الرسم) مسار مغلق كحلبة
    styles: dict[str, Style] = Field(default_factory=lambda: {"main": Style()})
    markers: list[Marker] = Field(default_factory=list, max_length=500)
    zones: list[Zone] = Field(default_factory=list, max_length=300)
    decor: list[DecorLayer] = Field(default_factory=list, max_length=40)
    ground: Ground = Field(default_factory=Ground)
    sky: Sky = Field(default_factory=Sky)

    @field_validator("name")
    @classmethod
    def _n(cls, v):
        v = re.sub(r"[^A-Za-z0-9_\-]", "_", v).strip("_")
        return v or "Stage1"

    @field_validator("styles")
    @classmethod
    def _s(cls, v):
        if not v:
            raise ValueError("يجب أن يوجد نمط واحد على الأقل")
        for k in v:
            if not re.fullmatch(r"[A-Za-z0-9_\-]{1,30}", k):
                raise ValueError("اسم النمط: حروف لاتينية وأرقام وشرطات فقط")
        return v

    def loop_points(self) -> list[int]:
        """فهارس النقاط التي عندها حلقة (يُتجاهل أول نقطة في مسار مغلق)."""
        if self.mode != "spline":
            return []
        return [i for i, p in enumerate(self.points) if p.loop and not (self.closed and i == 0)]

    def segs(self) -> list[Piece]:
        """قطع منطقية موحّدة: في وضع القطع هي pieces؛ وفي وضع الرسم قطعة لكل مقطع بين نقطتين ثم قطعة لكل حلقة (بالترتيب)."""
        if self.mode == "pieces":
            return self.pieces
        n = len(self.points)
        m = max(0, n if self.closed else n - 1)
        out = [Piece(id=self.points[i].id, name=self.points[i].name, kind="gap" if self.points[i].gap_after else "straight", width_m=self.points[i].width_m, style=self.points[i].style) for i in range(m)]
        for i in self.loop_points():
            p = self.points[i]
            out.append(Piece(id=f"{p.id}_loop", name=p.name or "حلقة", kind="loop", radius_m=p.loop_radius_m, width_m=p.width_m, style=p.loop_style or p.style))
        return out

    def style_of(self, p: Piece) -> tuple[str, Style]:
        if p.style in self.styles:
            return p.style, self.styles[p.style]
        k = next(iter(self.styles))
        return k, self.styles[k]
