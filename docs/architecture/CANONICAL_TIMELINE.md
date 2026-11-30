# Canonical Timeline（REACH Timeline Contract v0.1，M0 草案）

- 狀態：M0 草案，待審查
- 參考：OpenTimelineIO 的 Timeline / Stack / Track / Clip / Gap / Transition / Marker / MediaReference 概念；**不直接以 OTIO 物件作為儲存格式**（OTIO 的 RationalTime 以浮點儲存 value），REACH 以整數幀＋有理數速率儲存，匯出時再轉換。
- 現況：`pipeline.timeline()` 為浮點秒、只列 shots；`_compose_run` 強制 `fps=24`。兩者保留不動，Canonical Timeline 為新實體。

---

## 1. 時間表示

| 概念 | 表示 | 例 |
|---|---|---|
| Rate（fps） | 有理數字串 `"num/den"` | `"24000/1001"`（23.976）、`"25/1"`、`"30000/1001"` |
| 時間點／長度 | **整數幀數**（在 timeline rate 下） | `start_frame: 120` |
| 媒體原始時間 | `{value: int, rate: "num/den"}`（媒體自身 time_base） | 影片 `{value: 360360, rate: "1/90000"}` |
| 音訊 | 樣本數 + 取樣率 | `{samples: 220500, rate: 44100}` |

- **兩套座標分開**（審查 P2-7，與 OTIO 的 source/sequence 區分一致）：
  - **來源範圍** `source_range` 以媒體**原生** rate 表示（影片原生幀、音訊樣本、或 time_base ticks），永不換算存檔，因此 25fps 素材在 23.976 序列中也能無損保存。
  - **序列位置** `timeline_start/end` 以 timeline rate 整數幀表示。
  - 兩者的對應只在顯示與匯出時計算；換算有餘數時，匯出器依目標格式規則（XMEML 幀、FCPXML 有理數秒、OTIO RationalTime）寫入，並在 Compatibility Report 列出「需 conform／非整幀對齊」的片段。
- 媒體長度由 **ffprobe 的 `duration_ts` × `time_base`** 取得（整數運算），**不使用 `duration` 浮點欄位**；換算到 timeline rate 時以**向下取整到完整幀**並記錄餘數於 metadata。
- 禁止任何地方以浮點秒累加位置；所有加總以整數幀進行。
- Drop-frame 時碼只是顯示格式（29.97 DF），不影響內部幀數。

## 2. Schema

```jsonc
{
  "schema": "reach.timeline/1",
  "timeline_id": "tl_…", "revision": 5,
  "director_project_id": "dp_…",
  "name": "Q4 發表會精華 v5",
  "timebase": {"rate": "24000/1001", "drop_frame": false, "start_timecode": "01:00:00:00"},
  "resolution": {"width": 1920, "height": 1080, "pixel_aspect": "1/1"},
  "audio": {"sample_rate": 48000, "channels": 2},
  "sequence": {
    "duration_frames": 2158,
    "tracks": [
      {"track_id": "V1", "kind": "video", "items": [
        {"type": "clip", "clip_id": "clp_…", "shot_id": "sh_…", "asset_id": "ast_…", "asset_version_id": "av_…",
         "media_ref": "mr_01",
         "source_range": {"start": {"value": 0, "rate": "25/1"},          // 來源座標：媒體原生 rate（審查 P2-7）
                          "duration": {"value": 125, "rate": "25/1"}},    // 125 幀 @25fps = 5 秒
         "timeline_start": 0, "timeline_end": 119,                        // 序列座標：5 × 24000/1001 = 120000/1001 = 119 + 881/1001 → 取 119 幀
         "duration": 119,
         "metadata_conform": {"remainder": "881/1001"},                   // 未對齊整幀的餘數（序列幀），報告列出
         "speed": "1/1",
         "metadata": {"prompt_hash": "…", "job_id": "…"}},
        {"type": "transition", "transition_id": "tr_…", "kind": "cross_dissolve", "duration": 12,   // 範例省略其後片段
         "in_offset": 6, "out_offset": 6},
        {"type": "gap", "duration": 24}
      ]},
      {"track_id": "A1", "kind": "audio", "role": "dialogue", "items": [
        {"type": "clip", "clip_id": "clp_…", "media_ref": "mr_tts_01",
         "source_range": {"start": {"value": 0, "rate": "48000/1"}, "duration": {"value": 192192, "rate": "48000/1"}},
         "timeline_start": 10, "timeline_end": 106, "duration": 96, "gain_db": -3.0, "fades": {"in": 6, "out": 6}}]},
      {"track_id": "A2", "kind": "audio", "role": "music", "items": []},
      {"track_id": "A3", "kind": "audio", "role": "effects", "items": []},
      {"track_id": "S1", "kind": "subtitle", "items": [
        {"type": "caption", "caption_id": "cap_…", "timeline_start": 10, "timeline_end": 106, "text": "…", "language": "zh-TW"}]}
    ]
  },
  "markers": [{"marker_id": "mk_…", "frame": 0, "duration": 0, "name": "Shot 1", "color": "blue", "note": "sh_…"}],
  "media_references": {
    "mr_01": {"asset_version_id": "av_…", "relative_path": "media/sh_3f9a_v3.mp4", "sha256": "…",
              "kind": "video", "codec": "h264", "width": 1280, "height": 720,
              "rate": "25/1", "duration": {"value": 450000, "rate": "1/90000"}, "has_audio": true}   // 450000/90000 = 5 秒
  },
  "metadata": {"built_from": {"plan_id": "pp_…", "plan_revision": 3}, "generator": "reach-timeline/0.1"}
}
```

## 3. 規則

1. `timeline_build` 只使用**實際存在**的 AssetVersion；長度取自媒體探測，不取 `Shot.duration_estimate`。估計與實際差異寫入 build 報告。
2. 片段媒體 rate 與 timeline rate 不同時：`source_range` 維持原生 rate；`timeline_end - timeline_start` 取「來源長度換算後向下取整的序列幀數」，餘數記錄在 clip metadata；`speed` 維持 `1/1`，由 NLE 端 conform；報告列出「需要 conform 的片段」。
3. 同軌項目不得重疊（transition 例外，依 in/out offset）；違反即 422。
4. 每個 clip 必須可追溯 `shot_id → asset_version_id → job_id`。
5. Timeline 是新 revision 制；修改產生新 revision，ExportRecord 綁定 `timeline_id@revision`。
6. 字幕軌在匯出時另產 SRT（UTF-8、`HH:MM:SS,mmm`，以幀換算毫秒並四捨五入到毫秒）。

## 4. 與現有 compose 的關係

- `compose` 節點繼續用於「快速成片預覽」。
- M7 起 compose 可選擇「從 Timeline 渲染」：以 Timeline 為唯一來源產生 FFmpeg filtergraph（取代目前硬寫 `fps=24` 的作法），確保成片與匯出時間軸一致。

## 5. 驗收（M7）

- [ ] 23.976 / 25 / 29.97 三種 rate 下，100 個片段串接後總長與逐段幀數加總完全相等（無漂移）
- [ ] 以 ffprobe 實測輸出影片長度，與 `duration_frames` 差 ≤ 1 幀
- [ ] 媒體長度短於估計時，Timeline 以實際長度建立並在報告標示
- [ ] 25fps 素材從第 1 幀起裁切放入 `24000/1001` 序列，來源範圍匯出到 OTIO／FCPXML 後回讀無損
