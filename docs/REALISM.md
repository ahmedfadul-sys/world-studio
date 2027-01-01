# 32 تقنية واقعية في World Studio

تُطبَّق تلقائياً في تصدير Godot حسب الجودة (low / medium / high). المصدر: وثائق Godot 4 وشروحات الإضاءة.

| # | بالعربية | المصطلح | الحالة | أين |
|---|---|---|---|---|
| 1 | ظلال ناعمة | Soft shadows (PCSS) | ✅ مطبّق الآن | Sun.light_angular_distance + shadow_blur + فلتر ظلال ناعم |
| 2 | إضاءة عالمية | Global Illumination (SDFGI) | ✅ مطبّق الآن | Environment.sdfgi_* (جودة عالية، Forward+) |
| 3 | إضاءة غير مباشرة على الشاشة | SSIL | ✅ مطبّق الآن | Environment.ssil_* (عالية) |
| 4 | انسداد محيطي | SSAO | ✅ مطبّق الآن | Environment.ssao_* مضبوطة (عالية) |
| 5 | انعكاسات الشاشة | SSR | ✅ مطبّق الآن | Environment.ssr_* (عالية) |
| 6 | ضباب حجمي وأشعة الشمس | Volumetric fog / God rays | ✅ مطبّق الآن | Environment.volumetric_fog_* + Sun.light_volumetric_fog_energy (عالية) |
| 7 | منظور جوي | Aerial perspective | ✔ مطبّق سابقاً | fog_aerial_perspective |
| 8 | تبعثر الضوء نحو الشمس | Fog sun scatter | ✅ مطبّق الآن | Environment.fog_sun_scatter |
| 9 | تحويل ألوان سينمائي | Tonemapping (AgX/ACES) | ✔ مطبّق سابقاً | tonemap_mode + ضبط tonemap_white |
| 10 | تعريض تلقائي | Auto exposure | ✅ مطبّق الآن | CameraAttributesPractical (عالية، Forward+) |
| 11 | توهج | Bloom / Glow | ✅ مطبّق الآن | Environment.glow_* مضبوط (متوسطة وعالية) |
| 12 | تصحيح الألوان | Color grading / Adjustments | ✅ مطبّق الآن | Environment.adjustment_* (تباين/تشبع خفيف) |
| 13 | عمق الميدان | Depth of field | ⛔ غير مناسب/مدعوم | متوقف عمداً: يضر بوضوح اللعب؛ متاح في CameraAttributes لمن يريده |
| 14 | مضاد تعرّج زمني | TAA | ✅ مطبّق الآن | Viewport.use_taa (عالية) — tools/realism.gd |
| 15 | MSAA | Multisample AA | ✔ مطبّق سابقاً | project.godot حسب الجودة |
| 16 | إزالة الحزوز اللونية | Debanding | ✅ مطبّق الآن | Viewport.use_debanding |
| 17 | تصفية مائلة 16x | Anisotropic filtering | ✅ مطبّق الآن | Viewport.anisotropic_filtering_level |
| 18 | ظلال مقسّمة متدرجة | PSSM cascades + blend | ✅ مطبّق الآن | directional_shadow_blend_splits + fade |
| 19 | دقة خريطة الظل | Shadow atlas size | ✅ مطبّق الآن | RenderingServer.directional_shadow_atlas_set_size |
| 20 | انحياز الظل | Shadow bias / normal bias | ✅ مطبّق الآن | Sun.shadow_bias / shadow_normal_bias |
| 21 | سماء HDRI وإضاءة IBL | HDRI / IBL | ✔ مطبّق سابقاً | Poly Haven HDRI + الأجواء |
| 22 | خامات PBR | PBR (albedo/normal/roughness) | ✔ مطبّق سابقاً | Poly Haven + tf_terrain.gdshader |
| 23 | كسر التبليط | Anti-tiling | ✔ مطبّق سابقاً | في شادر التضاريس |
| 24 | مزج بالارتفاع وإسقاط ثلاثي | Height blend / triplanar | ✔ مطبّق سابقاً | في شادر التضاريس |
| 25 | بلل وثلج | Wetness / snow | ✔ مطبّق سابقاً | weather |
| 26 | ماء بعمق وانكسار ورغوة | Water shader | ✔ مطبّق سابقاً | water_setup.gd |
| 27 | رياح النباتات | Vegetation wind | ✔ مطبّق سابقاً | wind |
| 28 | مستويات تفاصيل ولوحات بديلة | LOD + impostors | ✔ مطبّق سابقاً | meshoptimizer + scatter |
| 29 | إخفاء ما لا يُرى | Occlusion culling | ✅ مطبّق الآن | Viewport.use_occlusion_culling (يحتاج Occluders في لعبتك) |
| 30 | دورة نهار/ليل وطقس | Day-night / weather | ✔ مطبّق سابقاً | moods + weather |
| 31 | أصوات بيئية | Ambient audio | ✔ مطبّق سابقاً | procedural nature sounds |
| 32 | تتبع الأشعة | Ray tracing | ⛔ غير مناسب/مدعوم | غير مدعوم في Godot؛ SDFGI + SSR أقرب بديل |

ملاحظة: SDFGI وSSIL وSSR وSSAO والضباب الحجمي والتعريض التلقائي تحتاج Forward+ (الجودة العالية). الجودة المنخفضة تبقى خفيفة لأجهزة 4 جيجا.
