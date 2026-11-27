# 視覺特效（Cinematic VFX Presets）

資料：`data/vfx_presets.json`，18 種，每種 11 欄：中文名、英文名、適用場景、攝影機運動、主體運動、環境運動、正向模板、負向模板、所需模型能力、已知限制、建議時長與剪輯。

18 種 id：bullet-time、orbit-360、time-freeze、dolly-zoom、crash-zoom、speed-ramp、slow-motion、fpv-flythrough、long-take、rack-focus、match-cut、motion-blur、particle-dissolve、cinematic-explosion、holographic-ui、cyberpunk-digital-world、time-lapse、hyperlapse。

`model_caps` 代碼：`image-to-video`／`image`／`video` 對應 capabilities.json 的 input_modes／kind；`needs_first_frame` 同名維度；`long_duration` 對應 duration_seconds；`camera_motion_follow`（prompt 能否驅動運鏡）無對應維度，一律視為 unknown，需實測。

使用：
1. 讀該 preset 的 `model_caps` 與 `limits`，對照 capabilities.json。
2. 不滿足或 `unknown` → 先小成本實測，或改為剪輯層實現（speed-ramp、match-cut、slow-motion 的 retime）。
3. 把 `positive` 當起點，依首幀與主體改寫，不要原樣貼。
4. 文字類效果（holographic-ui）文字於後製疊加。
