"""أصوات الطبيعة المولَّدة بالكود (لا تحميل من الإنترنت، فلا حقوق): رياح، مطر، صراصير، طيور، ورعد (3 أنواع).

التكرارات (loops) دورية بالبناء فتلتحم بلا فجوة. تُصدَّر WAV أحادية 22.05 كيلوهرتز (≈3.5 ميغابايت للكل)،
وسكربت tools/ambience.gd يخلط الأصوات حسب الطقس ووقت اليوم (حتى أثناء دورة النهار) والرياح، ويومض البرق مع الرعد.
قواعد الخلط نفسها مستعملة في المعاينة (frontend/src/ambience.ts) — تأكّد من تطابقها عند التعديل (اختبار يفحص الثوابت).
"""
from __future__ import annotations
import io, wave
from typing import Dict
import numpy as np

SR = 22050
LOOP_S = 12.0
NAMES = ("wind", "rain", "crickets", "birds", "thunder1", "thunder2", "thunder3")

# معاملات الخلط (مطابقة لـ ambience.ts)
WIND_BASE, WIND_GAIN, WIND_STORM = 0.12, 0.88, 0.30
THUNDER_RAIN_MIN, THUNDER_STORM_MIN = 0.55, 0.60
THUNDER_GAP_S = (9.0, 26.0)


def mix_levels(wind_strength: float, rain: float, storm: float, day: float, snow: bool = False) -> Dict[str, float]:
    """مستويات الأصوات 0..1 قبل المستوى العام. rain = شدة المطر (0 إن لم يكن مطراً)، storm = قتامة الغيوم، day = 0 ليلاً … 1 نهاراً."""
    c = lambda x: max(0.0, min(1.0, x))
    return {"wind": c(WIND_BASE + WIND_GAIN * wind_strength + WIND_STORM * storm), "rain": c(rain),
            "birds": c(day * (1 - rain) * (1 - 0.7 * storm)) * (0.0 if snow else 1.0), "crickets": c((1 - day) * (1 - rain)) * (0.0 if snow else 1.0)}


def thunder_active(rain: float, storm: float) -> bool:
    return rain > THUNDER_RAIN_MIN or storm > THUNDER_STORM_MIN


# ───────────── التوليد ─────────────
def _rng(name: str) -> np.random.Generator:
    return np.random.default_rng(sum(map(ord, name)) * 7919)


def _filt(x: np.ndarray, lo: float, hi: float, tilt: float = 0.0) -> np.ndarray:
    """مرشّح نطاق في مجال الترددات (دوري بطبيعته). tilt: ميل الطيف (1 = ضوضاء وردية)."""
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.where((f >= lo) & (f <= hi), 1.0, 0.0) * (np.maximum(f, 20.0) / 1000.0) ** (-tilt / 2)
    # حواف ناعمة
    g *= np.clip((f - lo) / max(lo * 0.3, 1.0), 0, 1) * np.clip((hi - f) / max(hi * 0.2, 1.0), 0, 1)
    return np.fft.irfft(X * g, len(x))


def _norm(x: np.ndarray, peak: float = 0.85) -> np.ndarray:
    return x / (np.max(np.abs(x)) + 1e-9) * peak


def wind() -> np.ndarray:
    r = _rng("wind"); n = int(SR * LOOP_S); t = np.arange(n) / SR
    base = _filt(r.standard_normal(n), 60, 1400, 1.0)
    hiss = _filt(r.standard_normal(n), 800, 5000, 0.5) * 0.25
    mod = 0.65 + 0.2 * np.sin(2 * np.pi * 1 * t / LOOP_S * 1 + 0.5) + 0.15 * np.sin(2 * np.pi * 3 * t / LOOP_S + 2.0) + 0.1 * np.sin(2 * np.pi * 7 * t / LOOP_S + 4.0)
    return _norm((base + hiss * mod) * mod)


def rain() -> np.ndarray:
    r = _rng("rain"); n = int(SR * LOOP_S)
    bed = _filt(r.standard_normal(n), 1200, 9500, 0.2)
    drops = np.zeros(n)
    for _ in range(int(LOOP_S * 160)):
        i = r.integers(0, n); L = int(SR * r.uniform(0.002, 0.008)); env = np.exp(-np.arange(L) / (L / 4)) * r.uniform(0.2, 1.0)
        seg = r.standard_normal(L) * env
        idx = (i + np.arange(L)) % n; drops[idx] += seg                                   # دوري: يلتف عند الحافة
    return _norm(bed * 0.8 + _filt(drops, 2500, 10000) * 1.6)


def crickets() -> np.ndarray:
    r = _rng("crickets"); n = int(SR * LOOP_S); t = np.arange(n) / SR; out = np.zeros(n)
    for k in range(6):
        f = r.uniform(4200, 5100); pulse_rate = 28 + 2 * k; burst_rate = 2 + (k % 3)          # أعداد صحيحة من الدورات في 12 ثانية: دوري
        ph = r.uniform(0, 1)
        pulses = (np.sin(2 * np.pi * (pulse_rate * LOOP_S) / LOOP_S * t + ph * 6.28) > 0.2).astype(float)
        bursts = (np.sin(2 * np.pi * (burst_rate * LOOP_S) / LOOP_S * t + r.uniform(0, 6.28)) > 0.1).astype(float)
        gate = np.convolve(pulses * bursts, np.hanning(int(SR * 0.002)) / np.hanning(int(SR * 0.002)).sum(), mode="same")
        out += np.sin(2 * np.pi * f * t + r.uniform(0, 6.28)) * gate * r.uniform(0.5, 1.0)
    return _norm(out, 0.7)


def birds() -> np.ndarray:
    r = _rng("birds"); n = int(SR * LOOP_S); out = np.zeros(n)
    for _ in range(11):
        dur = r.uniform(0.08, 0.28); L = int(SR * dur); start = int(r.uniform(0.2, LOOP_S - dur - 0.2) * SR)
        tt = np.arange(L) / SR; f0 = r.uniform(2200, 4600); sweep = r.uniform(-1500, 2500); trem = r.uniform(18, 40)
        ph = 2 * np.pi * (f0 * tt + 0.5 * sweep * tt ** 2 / dur)
        env = np.sin(np.pi * tt / dur) ** 1.5
        chirp = np.sin(ph) * env * (0.7 + 0.3 * np.sin(2 * np.pi * trem * tt))
        for rep in range(r.integers(1, 4)):                                              # تغريدة مكرَّرة
            s = start + rep * int(L * 1.25)
            if s + L < n - SR // 4:
                out[s:s + L] += chirp * r.uniform(0.5, 1.0)
    return _norm(out, 0.6)


def thunder(variant: int) -> np.ndarray:
    r = _rng(f"thunder{variant}"); dur = (6.0, 8.5, 7.0)[variant - 1]; n = int(SR * dur); t = np.arange(n) / SR
    crack = _filt(r.standard_normal(n), 200, 5000) * np.exp(-t / 0.18) * (t < 0.7)
    rumble = _filt(r.standard_normal(n), 25, 220, 1.0)
    env = np.exp(-t / (1.8 + variant * 0.4))
    for _ in range(6 + variant):                                                         # ارتدادات متدحرجة
        c = r.uniform(0.3, dur * 0.7); w = r.uniform(0.3, 1.0); env += r.uniform(0.2, 0.7) * np.exp(-((t - c) / w) ** 2) * np.exp(-t / 5)
    x = crack * 0.9 + rumble * env * 1.4
    x *= np.minimum(1.0, t / 0.02) * np.minimum(1.0, (dur - t) / 1.2)
    return _norm(x, 0.95)


def render(name: str) -> np.ndarray:
    if name.startswith("thunder"):
        return thunder(int(name[-1]))
    return {"wind": wind, "rain": rain, "crickets": crickets, "birds": birds}[name]()


def wav_bytes(name: str) -> bytes:
    pcm = (np.clip(render(name), -1, 1) * 32767).astype("<i2").tobytes()
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
    return b.getvalue()


# ───────────── سكربت Godot ─────────────
def settings(project) -> dict:
    A, W, M = project.ambience, project.weather, project.mood
    rain_lvl = W.intensity if (W.enabled and W.kind == "rain") else 0.0
    return {"volume": A.volume, "wind": A.wind, "rain": A.rain, "thunder": A.thunder, "crickets": A.crickets, "birds": A.birds,
            "wind_strength": project.wind.strength if project.wind.enabled else 0.1, "rain_level": rain_lvl,
            "storm": M.cloud_dark if M.enabled else 0.0, "snow": bool(W.enabled and W.kind == "snow"),
            "day": None}


def ambience_gd(project) -> str:
    s = settings(project)
    from . import moods
    day = moods.resolve(project.mood, project.wind)["day_factor"] if project.mood.enabled else 1.0
    b = lambda v: str(bool(v)).lower()
    return f'''extends Node
## أصوات طبيعة TerrainForge (رياح، مطر، رعد مع وميض برق، صراصير ليلاً، طيور نهاراً). تتبع الطقس ووقت اليوم (ودورة النهار إن وُجدت) تلقائياً.
## يُوصَل من level.gd؛ لا إعداد يدوي. للتحكم: master_volume (0..1) و queue_free() للإيقاف.
const WIND_ON := {b(s["wind"])}
const RAIN_ON := {b(s["rain"])}
const THUNDER_ON := {b(s["thunder"])}
const CRICKETS_ON := {b(s["crickets"])}
const BIRDS_ON := {b(s["birds"])}
const WIND_STRENGTH := {s["wind_strength"]:.3f}
const RAIN_LEVEL := {s["rain_level"]:.3f}
const STORM := {s["storm"]:.3f}
const SNOW := {b(s["snow"])}
const DAY_STATIC := {day:.3f}
const WIND_BASE := {WIND_BASE}
const WIND_GAIN := {WIND_GAIN}
const WIND_STORM := {WIND_STORM}
const THUNDER_GAP_MIN := {THUNDER_GAP_S[0]}
const THUNDER_GAP_MAX := {THUNDER_GAP_S[1]}
const THUNDER_RAIN_MIN := {THUNDER_RAIN_MIN}
const THUNDER_STORM_MIN := {THUNDER_STORM_MIN}
@export_range(0.0, 1.0) var master_volume := {s["volume"]:.2f}

var _level: Node3D
var _loops := {{}}
var _vol := {{}}
var _thunder: Array[AudioStream] = []
var _thunder_player: AudioStreamPlayer
var _flash: DirectionalLight3D
var _next_thunder := 0.0

func setup(level: Node3D, root_dir: String) -> void:
	_level = level
	for n in ["wind", "rain", "crickets", "birds"]:
		if not ResourceLoader.exists(root_dir + "/audio/" + n + ".wav"):
			continue
		var st := load(root_dir + "/audio/" + n + ".wav") as AudioStreamWAV
		if st == null:
			continue
		st = st.duplicate() as AudioStreamWAV
		st.loop_mode = AudioStreamWAV.LOOP_FORWARD
		st.loop_begin = 0
		st.loop_end = st.data.size() / 2
		var p := AudioStreamPlayer.new()
		p.stream = st
		p.volume_db = -80.0
		add_child(p)
		p.play()
		_loops[n] = p
		_vol[n] = 0.0
	for i in 3:
		var tp := root_dir + "/audio/thunder" + str(i + 1) + ".wav"
		var t := load(tp) as AudioStream if ResourceLoader.exists(tp) else null
		if t != null:
			_thunder.append(t)
	_thunder_player = AudioStreamPlayer.new()
	add_child(_thunder_player)
	_flash = DirectionalLight3D.new()
	_flash.name = "LightningFlash"
	_flash.light_color = Color(0.82, 0.88, 1.0)
	_flash.light_energy = 0.0
	_flash.shadow_enabled = false
	_flash.rotation_degrees = Vector3(-70.0, randf() * 360.0, 0.0)
	add_child(_flash)
	_next_thunder = randf_range(THUNDER_GAP_MIN, THUNDER_GAP_MAX) * 0.5

func _day() -> float:
	var dc := _level.get_node_or_null("DayCycleSetup")
	if dc != null:
		return dc.call("day_factor")
	return DAY_STATIC

func _target(name: String, day: float) -> float:
	match name:
		"wind":
			return clampf(WIND_BASE + WIND_GAIN * WIND_STRENGTH + WIND_STORM * STORM, 0.0, 1.0) if WIND_ON else 0.0
		"rain":
			return clampf(RAIN_LEVEL, 0.0, 1.0) if RAIN_ON else 0.0
		"birds":
			return 0.0 if (SNOW or not BIRDS_ON) else clampf(day * (1.0 - RAIN_LEVEL) * (1.0 - 0.7 * STORM), 0.0, 1.0)
		"crickets":
			return 0.0 if (SNOW or not CRICKETS_ON) else clampf((1.0 - day) * (1.0 - RAIN_LEVEL), 0.0, 1.0)
	return 0.0

func _process(delta: float) -> void:
	var day := _day()
	for n in _loops.keys():
		_vol[n] = lerpf(_vol[n], _target(n, day), clampf(delta * 0.8, 0.0, 1.0))
		var v: float = _vol[n] * master_volume
		(_loops[n] as AudioStreamPlayer).volume_db = linear_to_db(v) if v > 0.001 else -80.0
	if THUNDER_ON and not _thunder.is_empty() and (RAIN_LEVEL > THUNDER_RAIN_MIN or STORM > THUNDER_STORM_MIN):
		_next_thunder -= delta
		if _next_thunder <= 0.0:
			_next_thunder = randf_range(THUNDER_GAP_MIN, THUNDER_GAP_MAX)
			_strike()

func _strike() -> void:
	var tw := create_tween()
	_flash.rotation_degrees.y = randf() * 360.0
	tw.tween_property(_flash, "light_energy", 2.4, 0.04)
	tw.tween_property(_flash, "light_energy", 0.2, 0.08)
	tw.tween_property(_flash, "light_energy", 1.6, 0.04)
	tw.tween_property(_flash, "light_energy", 0.0, 0.35)
	await get_tree().create_timer(randf_range(0.3, 3.0)).timeout      # المسافة: الرعد يتأخر عن البرق
	_thunder_player.stream = _thunder[randi() % _thunder.size()]
	_thunder_player.volume_db = linear_to_db(clampf(master_volume * randf_range(0.7, 1.0), 0.001, 1.0))
	_thunder_player.play()
'''


def files(project) -> Dict[str, bytes | str]:
    if not project.ambience.enabled:
        return {}
    a = project.ambience
    need = {"wind": a.wind, "rain": a.rain and project.weather.enabled and project.weather.kind == "rain", "crickets": a.crickets, "birds": a.birds,
            "thunder1": a.thunder, "thunder2": a.thunder, "thunder3": a.thunder}
    out: Dict[str, bytes | str] = {f"audio/{n}.wav": wav_bytes(n) for n, on in need.items() if on}
    out["tools/ambience.gd"] = ambience_gd(project)
    out["audio/README.txt"] = "أصوات مولَّدة بالكود بواسطة TerrainForge (CC0): لا حقوق. تُخلط تلقائياً بواسطة tools/ambience.gd.\n"
    return out
