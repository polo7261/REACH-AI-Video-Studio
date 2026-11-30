# NLE Export Bridge 與相容性矩陣（M0 草案）

- 狀態：M0 草案。**下表「已確認」欄只代表廠商文件／公開資訊的說法；REACH 產出的檔案在三套軟體實際匯入之前，一律為「未驗證」。**
- 第一階段只做**單向**、可編輯的時間軸交付；不宣稱雙向同步。

---

## 1. 相容性矩陣（交付 10）

| 目標 | 格式 | 依據 | REACH 狀態 | 備註 |
|---|---|---|---|---|
| **Premiere Pro** | **FCP7 XML（XMEML v4/v5）** | Adobe 文件：Premiere 讀 FCP7 的 `.xml`，**不讀 FCPX 的 `.fcpxml`** | 計畫（M7）、未驗證 | 主要交付格式 |
| Premiere Pro | OTIO | Adobe 社群公告曾於 Beta 提供 OTIO 匯入/匯出 | **不列入第一階段** | 正式版支援狀態待查證後再評估 |
| Premiere Pro | FCPXML | 不支援原生匯入 | **不提供** | 禁止宣稱可直接匯入 |
| **DaVinci Resolve** | **OTIO（`.otio`／`.otioz`）** | Resolve 自 18.5 起支援 OTIO 匯入/匯出（官方手冊有 OTIO conform 章節） | 計畫（M7）、未驗證 | 主要交付格式；`.otioz` 可內含媒體 |
| DaVinci Resolve | FCP7 XML | Resolve 可匯入 FCP XML 類時間軸 | 計畫（M7）、未驗證 | 備援格式，與 Premiere 共用產生器 |
| DaVinci Resolve | Scripting API `ImportTimelineFromFile` | Resolve 腳本 API | M8 研究 | Desktop Bridge |
| **Final Cut Pro** | **FCPXML** | Apple 官方 FCPXML Reference；公開 DTD 為 1.10；FCP 11.2 → 1.13、FCP 12.0 → 1.14 | 計畫（M7）、未驗證 | 預設輸出 **1.10**（可公開取得 DTD 驗證、相容 FCP 10.6+）；1.13/1.14 待實測後開放 |
| Final Cut Pro | `.fcpxmld` bundle | Apple 建議文件與媒體放同一 bundle | M7 選配 | |
| Final Cut Pro | Apple Events | macOS 自動化 | M8 研究 | |

## 2. 各格式對應

| REACH | XMEML | FCPXML | OTIO |
|---|---|---|---|
| rate `24000/1001` | `<timebase>24</timebase><ntsc>TRUE</ntsc>` | `frameDuration="1001/24000s"` | `RationalTime(rate=23.976…)`（以 `24000/1001` 計算後寫入） |
| 幀數位置 | 整數幀 | 有理數秒 `"N*1001/24000s"` | `RationalTime(value=幀數, rate)` |
| video track | `<video><track>` | spine（primary storyline）＋ connected clips（lane） | `Track(kind=Video)` |
| audio role | `<audio><track>` | `audioRole="dialogue|music|effects"` | `Track(kind=Audio)` + metadata |
| transition | `<transitionitem>` Cross Dissolve | `<transition>` | `Transition` |
| marker | `<marker>` | `<marker>` | `Marker` |
| subtitle | 不支援 → 另附 SRT | `<caption>`（需實測）＋ SRT | 不支援 → 另附 SRT |
| media path | `file://` 絕對 URL（套件相對路徑轉換） | `src="file://…"` 或 bundle 內相對 | `ExternalReference(target_url)` |

非 NTSC 整數 rate（25、30）→ `<ntsc>FALSE</ntsc>`。

## 3. Adapter 架構

```
reach_video/nle/
  timeline_model.py      # 讀 Canonical Timeline，提供整數幀運算
  xmeml.py               # FCP7 XML v5 產生器（Premiere / Resolve）
  fcpxml.py              # FCPXML 1.10 產生器（+ DTD 驗證）
  otio_export.py         # 使用 opentimelineio 官方套件
  package.py             # Media Package、Relink Manifest、Compatibility Report
  validate.py            # xmllint DTD、OTIO 反序列化回讀、時間一致性檢查
```

每個 adapter 實作 `export(timeline, options) -> ExportResult{files[], report}`，不得修改 Timeline。

## 4. 共通交付套件

```
REACH_Q4_v5_premiere/
  timeline.xml                     # 或 .fcpxml / .otio
  media/
    video/sh_3f9a_v3.mp4
    audio/tts_01.wav  music_01.wav  sfx_01.wav
    subtitle/zh-TW.srt
  relink_manifest.json             # asset_version_id ↔ 相對路徑 ↔ sha256 ↔ 原始檔名
  compatibility_report.md          # 不支援的轉場/特效/字幕、rate conform 清單、驗證狀態
  checksums.sha256
```

| 項目 | 規格 |
|---|---|
| 影片 | MP4（H.264，原樣複製）；選配 MOV/ProRes 422（轉檔 Job） |
| 音訊 | WAV 48kHz/24-bit（由原始音訊轉檔）；保留原檔於 `originals/`（選配） |
| 字幕 | SRT UTF-8 |
| Relink | 檔名穩定（`<shot_id>_v<n>.<ext>`）；路徑全部相對於套件根 |

## 5. Compatibility Report 內容

- 目標軟體、格式版本、產出時間、Timeline revision。
- 驗證結果：DTD/Schema（自動）、**目標軟體實際匯入（手動；未做 = 「未驗證」）**。
- 降級清單：不支援的轉場 → 改 Cross Dissolve；不支援的字幕 → 另附 SRT；速度變化 → 未套用。
- Rate conform 清單、缺失媒體清單。

## 6. 驗收（M7）

- [ ] 自動：XMEML/FCPXML 通過 DTD；OTIO 可被 `opentimelineio` 反序列化回讀且幀數一致
- [ ] 自動：三種格式總長與 Canonical Timeline `duration_frames` 一致
- [ ] **手動實測**（需實機，未做則報告標示未驗證）：Premiere 匯入 XMEML、Resolve 匯入 OTIO 與 XMEML、FCP 匯入 FCPXML 1.10；媒體自動連結、片段位置正確、音軌 role 正確
- [ ] 套件 checksums 全部通過
