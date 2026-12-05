# SKL-04E — External Platform & REACH Brand Normalization 稽核報告

> [!NOTE] HISTORICAL（r3 更正，2026-12-05）
> 本文件為 E1–E4 唯讀稽核階段的歷史快照：463 findings（SKL04E-0001～0463）。
> r1/r2 期間續號至 0466；r3 重算後正式總數 **467**（SKL04E-0001～0467，
> 含 3 筆 idol-mv 定位修正與 SKL04E-0467 補列）——以
> `docs/audit/skl04e_brand_manifest.json` 為準。本文件數字標 HISTORICAL，
> 不得與正式 manifest 混用。「26 項回歸＋711 項全套件」亦為當時歷史數字。

- **日期**：2026-12-05
- **分支**：`feat/skl-04e-brand-normalization`（基準 `08bdb6f` = SKL-04 最終交付）
- **Worktree**：`~/REACH-AI-Video-Studio-SKL04E`
- **階段**：E1–E6 完成（E5 品牌適配已執行，26 項 SKL-04 回歸 + 711 項全套件 OK）〔HISTORICAL〕
- **掃描範圍**：skill/ 全部 297 個 Skill（1,281 個文字檔：SKILL.md、meta.json、references、templates、scripts、assets）

---

## 0. 總覽

| 指標 | 值 |
|---|---|
| 掃描 Skill 數 | 297（全數保留，未動正文） |
| 掃描文字檔 | 1,281 |
| 命中總行數 | 463 |
| 受影響檔案 | 83 |
| Finding ID | SKL04E-0001 ～ SKL04E-0463 |

### 命中分佈（依品牌）

| 品牌 | 行數 | 檔案數 | 分類 | REACH 映射 | 已實作 |
|---|---|---|---|---|---|
| Lib Image（含 LibImage/libimage） | 330 | 70 | EXTERNAL_BRANDING | **REACH Image**（裁決批准） | ✅ seedream-5.0-pro（libtv provider） |
| Remotion | 60 | 6 | EXTERNAL_RUNTIME_DEPENDENCY | 資產內建，保留 | ✅ |
| Lib navo / Lib nano2 / LibNano | 40 | 5 | UNSUPPORTED_CAPABILITY | **暫不映射** | ❌ |
| img.shields.io badge | 13 | 5 | EXTERNAL_BRANDING | 無（裝飾性） | ❌ |
| 悠船 v7 | 11 | 3 | EXTERNAL_BRANDING | **暫不映射** | ❌ |
| Style Image V8.2 | 8 | 1 | OBFUSCATED_REFERENCE | NEEDS_REVIEW | ❌ |
| LibTV（哩布哩布） | 1 | 1 | PROVENANCE | libtv provider 已註冊 | ✅ |

### 隱晦字眼掃描結果（Section 3）

| 掃描項 | 結果 |
|---|---|
| 零寬字元 / Unicode 混淆 | **0** |
| 全形半形變體（Ｌｉｂ） | **0** |
| 分隔符混淆（l.i.b / L|I|B） | **0** |
| 簡繁變體 | 納入 pattern（悠船/哩布等無簡繁形態差異問題） |
| HTML 註解隱藏內容 | 38 處，全部為 `<!-- TOC -->` markdown 工具產物，**無品牌內容** |
| 「隱藏來源」指令 | 4 處，全部為**去水印正常操作指引**（去參考圖浮水印），非隱匿來源 |
| 品牌宣傳指令（關注/訂閱） | **0** |
| 外部 URL | 23 個網域；GitHub 9 處全屬 **SOURCE.md 授權溯源**（Apache-2.0，Section 4 保護）；volces.com/minimax.io 等屬模型文檔引用 |

## 1. E1 掃描方法

- Pattern：大小寫不敏感、允許空白/底線/連字號分隔；含使用者新裁定之 **LivTV** 平台名。
- 範圍：`SKILL.md`、`SKILL.*.md`、`meta.json`、`references/`、`templates/`、`scripts/`、`assets/`、`examples/`。
- 全程唯讀；`sha256_before` 已記錄於 manifest。

## 2. E2 分類

依 Section 5 規則；白名單（創作者、IP、影音平台、真實模型）命中**不在本矩陣**（保留不動）。
本矩陣僅列**必須清查**之 LivTV 平台家族與外部執行依賴。

## 3. E3 REACH 能力映射（詳見 skl04e_provider_mapping.yaml）

**REACH 既有 provider 盤點**（`reach_video/config.py`）：
- 雲端：aliyun（qwen3.7-plus、glm-5.2、wan2.7-image…）、minimax（MiniMax-M2.5、**image-01** ✅、H3 影片）、libtv（**seedream-5.0-pro** 未實測、MCP 會員模型）、volcano-plan（doubao-seedream-5.5 ✅、seedance 系列 quota）、volcano（doubao-seedream-5-5-261028 ✅）
- 地端：wan2.2、ltxv-2b、bluemagpie TTS、comfyui×2

**映射裁決點**：
1. **Lib Image → REACH Image**：裁決已批准。技術上對應 libtv provider 的 `seedream-5.0-pro`（未實測）或 volcano 的 `doubao-seedream-5.5`（已實測 200）。建議 E5 只改名稱，不綁死單一模型 ID。
2. **Lib navo pro**：能力（身份卡/多參考合成）未在 REACH 驗證 → **UNSUPPORTED_CAPABILITY**，不硬映射。
3. **悠船 v7**：UNSUPPORTED_CAPABILITY。
4. **Style Image V8.2**：疑似 Midjourney sref 別名，NEEDS_REVIEW。

## 4. E4 最小修改方案

| 項目 | 方案 | 影響 | 風險 |
|---|---|---|---|
| M1：Lib Image → REACH Image | 83 檔中 70 檔（330 行）純名稱替換；首次出現保留括註 | 僅名稱，不動流程邏輯 | 低 |
| M2：Lib navo/nano2 標記 | 5 檔 40 行加 `UNSUPPORTED_CAPABILITY` 註記（不刪原文） | Skill 載入不受影響 | 低 |
| M3：悠船標記 | 3 檔 11 行同上 | 同上 | 低 |
| M4：Style Image V8.2 | 待裁決：併入 Midjourney 表述或標記 | 1 檔 8 行 | 低 |
| M5：shields.io badge | 可選移除（README 裝飾） | 5 檔 13 行 | 無 |
| 不動項 | Remotion（內建資產）、LibTV provenance、GitHub SOURCE.md、全部白名單 | — | — |

## 5. 稽核矩陣（逐檔彙總；完整逐行版見 skl04e_brand_manifest.json）

| Finding ID | Skill 檔案 | 品牌 | 命中 | 影響執行 | REACH 映射 |
|---|---|---|---|---|---|
| SKL04E-0001–0011 | `MV音樂/fashion-visual-mv-creator/SKILL.en.md` | Lib Image | 5 行 (L28–L90) | 是 | REACH Image |
| SKL04E-0014–0027 | `MV音樂/fashion-visual-mv-creator/SKILL.md` | Lib Image | 6 行 (L3–L92) | 是 | REACH Image |
| SKL04E-0030–0043 | `MV音樂/fashion-visual-mv-creator/SKILL.zh-Hans.md` | Lib Image | 6 行 (L3–L90) | 是 | REACH Image |
| SKL04E-0046–0057 | `MV音樂/pop-music-video/SKILL.en.md` | Lib Image | 12 行 (L37–L188) | 是 | REACH Image |
| SKL04E-0058–0069 | `MV音樂/pop-music-video/SKILL.md` | Lib Image | 12 行 (L37–L191) | 是 | REACH Image |
| SKL04E-0070–0081 | `MV音樂/pop-music-video/SKILL.zh-Hans.md` | Lib Image | 12 行 (L37–L191) | 否 | REACH Image |
| SKL04E-0082–0118 | `分鏡前期/character-consistency-assets/SKILL.md` | Lib Image | 12 行 (L12–L308) | 是 | REACH Image |
| SKL04E-0122–0131 | `分鏡前期/cinematic-shot-scheduler/SKILL.en.md` | Lib Image | 10 行 (L26–L338) | 是 | REACH Image |
| SKL04E-0132–0142 | `分鏡前期/cinematic-shot-scheduler/SKILL.md` | Lib Image | 11 行 (L3–L340) | 是 | REACH Image |
| SKL04E-0143–0153 | `分鏡前期/cinematic-shot-scheduler/SKILL.zh-Hans.md` | Lib Image | 11 行 (L3–L338) | 是 | REACH Image |
| SKL04E-0159–0160 | `動畫動漫/cel-shaded-pv-director/SKILL.md` | Lib Image | 2 行 (L106–L182) | 是 | REACH Image |
| SKL04E-0161–0164 | `動畫動漫/pixar-animation-story-builder/SKILL.en.md` | Lib Image | 4 行 (L101–L272) | 是 | REACH Image |
| SKL04E-0165–0168 | `動畫動漫/pixar-animation-story-builder/SKILL.md` | Lib Image | 4 行 (L101–L273) | 是 | REACH Image |
| SKL04E-0169–0172 | `動畫動漫/pixar-animation-story-builder/SKILL.zh-Hans.md` | Lib Image | 4 行 (L101–L273) | 是 | REACH Image |
| SKL04E-0173–0176 | `動畫動漫/shinkai-aesthetic-styler/SKILL.en.md` | Lib Image | 4 行 (L23–L116) | 是 | REACH Image |
| SKL04E-0177–0180 | `動畫動漫/shinkai-aesthetic-styler/SKILL.md` | Lib Image | 4 行 (L23–L116) | 是 | REACH Image |
| SKL04E-0181–0184 | `動畫動漫/shinkai-aesthetic-styler/SKILL.zh-Hans.md` | Lib Image | 4 行 (L23–L116) | 是 | REACH Image |
| SKL04E-0185–0185 | `動畫動漫/toy-figure-animator/SKILL.en.md` | Lib Image | 1 行 (L188–L188) | 是 | REACH Image |
| SKL04E-0186–0186 | `動畫動漫/toy-figure-animator/SKILL.md` | Lib Image | 1 行 (L188–L188) | 是 | REACH Image |
| SKL04E-0187–0187 | `動畫動漫/toy-figure-animator/SKILL.zh-Hans.md` | Lib Image | 1 行 (L188–L188) | 是 | REACH Image |
| SKL04E-0196–0198 | `廣告TVC/neo-chinese-aesthetic-tvc/SKILL.en.md` | Lib Image | 3 行 (L152–L282) | 否 | REACH Image |
| SKL04E-0199–0201 | `廣告TVC/neo-chinese-aesthetic-tvc/SKILL.md` | Lib Image | 3 行 (L153–L284) | 否 | REACH Image |
| SKL04E-0202–0204 | `廣告TVC/neo-chinese-aesthetic-tvc/SKILL.zh-Hans.md` | Lib Image | 3 行 (L153–L284) | 否 | REACH Image |
| SKL04E-0209–0210 | `短劇漫劇/character-headless-three-view-builder/SKILL.md` | Lib Image | 2 行 (L39–L46) | 是 | REACH Image |
| SKL04E-0211–0211 | `短劇漫劇/pet-mockumentary-animator/SKILL.md` | Lib Image | 1 行 (L62–L62) | 是 | REACH Image |
| SKL04E-0272–0272 | `短劇漫劇/video-to-real-life-converter-audit/SKILL.md` | Lib Image | 1 行 (L12–L12) | 是 | REACH Image |
| SKL04E-0273–0275 | `短劇漫劇/xianxia-drama-planner/SKILL.en.md` | Lib Image | 3 行 (L22–L123) | 否 | REACH Image |
| SKL04E-0276–0278 | `短劇漫劇/xianxia-drama-planner/SKILL.md` | Lib Image | 3 行 (L22–L126) | 否 | REACH Image |
| SKL04E-0279–0281 | `短劇漫劇/xianxia-drama-planner/SKILL.zh-Hans.md` | Lib Image | 3 行 (L22–L126) | 否 | REACH Image |
| SKL04E-0282–0284 | `自媒體口播/tiangong-myth-aesthetic/SKILL.md` | Lib Image | 3 行 (L3–L426) | 是 | REACH Image |
| SKL04E-0285–0287 | `視覺風格/cinematic-image-transformer/SKILL.en.md` | Lib Image | 3 行 (L53–L287) | 是 | REACH Image |
| SKL04E-0288–0290 | `視覺風格/cinematic-image-transformer/SKILL.md` | Lib Image | 3 行 (L53–L287) | 是 | REACH Image |
| SKL04E-0291–0293 | `視覺風格/cinematic-image-transformer/SKILL.zh-Hans.md` | Lib Image | 3 行 (L53–L287) | 是 | REACH Image |
| SKL04E-0294–0311 | `視覺風格/cuyezhuyi/SKILL.en.md` | Lib Image | 18 行 (L19–L498) | 是 | REACH Image |
| SKL04E-0312–0322 | `視覺風格/cuyezhuyi/SKILL.md` | Lib Image | 11 行 (L8–L109) | 是 | REACH Image |
| SKL04E-0323–0333 | `視覺風格/cuyezhuyi/SKILL.zh-Hans.md` | Lib Image | 11 行 (L8–L109) | 是 | REACH Image |
| SKL04E-0334–0342 | `視覺風格/dreamcore-generator/SKILL.en.md` | Lib Image | 9 行 (L29–L165) | 是 | REACH Image |
| SKL04E-0343–0351 | `視覺風格/dreamcore-generator/SKILL.md` | Lib Image | 9 行 (L29–L160) | 是 | REACH Image |
| SKL04E-0352–0360 | `視覺風格/dreamcore-generator/SKILL.zh-Hans.md` | Lib Image | 9 行 (L29–L160) | 是 | REACH Image |
| SKL04E-0361–0364 | `視覺風格/image-hd-remaster/SKILL.md` | Lib Image | 4 行 (L3–L201) | 是 | REACH Image |
| SKL04E-0365–0367 | `視覺風格/oriental-aesthetic-film/SKILL.en.md` | Lib Image | 3 行 (L26–L137) | 否 | REACH Image |
| SKL04E-0368–0370 | `視覺風格/oriental-aesthetic-film/SKILL.md` | Lib Image | 3 行 (L22–L134) | 是 | REACH Image |
| SKL04E-0371–0373 | `視覺風格/oriental-aesthetic-film/SKILL.zh-Hans.md` | Lib Image | 3 行 (L22–L134) | 是 | REACH Image |
| SKL04E-0374–0374 | `視覺風格/video-to-real-life-converter/SKILL.en.md` | Lib Image | 1 行 (L8–L8) | 是 | REACH Image |
| SKL04E-0375–0375 | `視覺風格/video-to-real-life-converter/SKILL.md` | Lib Image | 1 行 (L8–L8) | 否 | REACH Image |
| SKL04E-0376–0376 | `視覺風格/video-to-real-life-converter/SKILL.zh-Hans.md` | Lib Image | 1 行 (L8–L8) | 否 | REACH Image |
| SKL04E-0377–0378 | `電商帶貨/ecommerce-ugc-ad-planner/SKILL.en.md` | Lib Image | 2 行 (L16–L24) | 是 | REACH Image |
| SKL04E-0379–0380 | `電商帶貨/ecommerce-ugc-ad-planner/SKILL.md` | Lib Image | 2 行 (L16–L24) | 是 | REACH Image |
| SKL04E-0381–0382 | `電商帶貨/ecommerce-ugc-ad-planner/SKILL.zh-Hans.md` | Lib Image | 2 行 (L16–L24) | 是 | REACH Image |
| SKL04E-0383–0383 | `電商帶貨/fashion-commerce-video-workflow/SKILL.en.md` | Lib Image | 1 行 (L252–L252) | 是 | REACH Image |
| SKL04E-0384–0384 | `電商帶貨/fashion-commerce-video-workflow/SKILL.md` | Lib Image | 1 行 (L31–L31) | 是 | REACH Image |
| SKL04E-0385–0385 | `電商帶貨/fashion-commerce-video-workflow/SKILL.zh-Hans.md` | Lib Image | 1 行 (L31–L31) | 是 | REACH Image |
| SKL04E-0386–0386 | `電影美學/a24-cinematic-aesthetic/SKILL.en.md` | Lib Image | 1 行 (L91–L91) | 否 | REACH Image |
| SKL04E-0387–0387 | `電影美學/a24-cinematic-aesthetic/SKILL.md` | Lib Image | 1 行 (L91–L91) | 是 | REACH Image |
| SKL04E-0388–0388 | `電影美學/a24-cinematic-aesthetic/SKILL.zh-Hans.md` | Lib Image | 1 行 (L91–L91) | 是 | REACH Image |
| SKL04E-0389–0389 | `電影美學/koreeda-film-aesthetic/SKILL.en.md` | Lib Image | 1 行 (L55–L55) | 是 | REACH Image |
| SKL04E-0390–0390 | `電影美學/koreeda-film-aesthetic/SKILL.md` | Lib Image | 1 行 (L57–L57) | 是 | REACH Image |
| SKL04E-0391–0391 | `電影美學/koreeda-film-aesthetic/SKILL.zh-Hans.md` | Lib Image | 1 行 (L55–L55) | 是 | REACH Image |
| SKL04E-0392–0392 | `電影美學/shunji-iwai-cinematic-aesthetic/SKILL.en.md` | Lib Image | 1 行 (L50–L50) | 是 | REACH Image |
| SKL04E-0393–0393 | `電影美學/shunji-iwai-cinematic-aesthetic/SKILL.md` | Lib Image | 1 行 (L50–L50) | 是 | REACH Image |
| SKL04E-0394–0394 | `電影美學/shunji-iwai-cinematic-aesthetic/SKILL.zh-Hans.md` | Lib Image | 1 行 (L50–L50) | 是 | REACH Image |
| SKL04E-0395–0395 | `電影美學/taiwan-new-wave-aesthetic/SKILL.en.md` | Lib Image | 1 行 (L44–L44) | 是 | REACH Image |
| SKL04E-0396–0396 | `電影美學/taiwan-new-wave-aesthetic/SKILL.md` | Lib Image | 1 行 (L44–L44) | 是 | REACH Image |
| SKL04E-0397–0397 | `電影美學/taiwan-new-wave-aesthetic/SKILL.zh-Hans.md` | Lib Image | 1 行 (L44–L44) | 是 | REACH Image |
| SKL04E-0398–0407 | `電影美學/wes-anderson-aesthetics/SKILL.en.md` | Lib Image | 10 行 (L25–L162) | 是 | REACH Image |
| SKL04E-0408–0417 | `電影美學/wes-anderson-aesthetics/SKILL.md` | Lib Image | 10 行 (L25–L164) | 否 | REACH Image |
| SKL04E-0418–0427 | `電影美學/wes-anderson-aesthetics/SKILL.zh-Hans.md` | Lib Image | 10 行 (L25–L164) | 否 | REACH Image |
| SKL04E-0428–0439 | `電影美學/wong-kar-wai-film-aesthetic/SKILL.en.md` | Lib Image | 12 行 (L30–L200) | 是 | REACH Image |
| SKL04E-0440–0451 | `電影美學/wong-kar-wai-film-aesthetic/SKILL.md` | Lib Image | 12 行 (L30–L204) | 否 | REACH Image |
| SKL04E-0452–0463 | `電影美學/wong-kar-wai-film-aesthetic/SKILL.zh-Hans.md` | Lib Image | 12 行 (L30–L204) | 否 | REACH Image |
| SKL04E-0002–0012 | `MV音樂/fashion-visual-mv-creator/SKILL.en.md` | Lib navo / Lib nano2 | 5 行 (L28–L90) | 是 | — |
| SKL04E-0015–0028 | `MV音樂/fashion-visual-mv-creator/SKILL.md` | Lib navo / Lib nano2 | 6 行 (L3–L92) | 是 | — |
| SKL04E-0031–0044 | `MV音樂/fashion-visual-mv-creator/SKILL.zh-Hans.md` | Lib navo / Lib nano2 | 6 行 (L3–L90) | 是 | — |
| SKL04E-0083–0120 | `分鏡前期/character-consistency-assets/SKILL.md` | Lib navo / Lib nano2 | 20 行 (L12–L347) | 是 | — |
| SKL04E-0205–0207 | `短劇漫劇/ancient-time-travel-film-creator/SKILL.md` | Lib navo / Lib nano2 | 3 行 (L91–L281) | 是 | — |
| SKL04E-0208–0208 | `短劇漫劇/chaoge-storyboard/meta.json` | LibTV / 哩布哩布 | 1 行 (L14–L14) | 否 | libtv provider（已註冊） |
| SKL04E-0212–0216 | `短劇漫劇/short-drama-edit/SKILL.md` | Remotion | 5 行 (L101–L131) | 否 | 字幕疊層 assets 已隨 skill 附帶 |
| SKL04E-0217–0226 | `短劇漫劇/short-drama-edit/assets/remotion/README.md` | Remotion | 10 行 (L1–L60) | 否 | 字幕疊層 assets 已隨 skill 附帶 |
| SKL04E-0227–0230 | `短劇漫劇/short-drama-edit/assets/remotion/package.json` | Remotion | 4 行 (L5–L13) | 否 | 字幕疊層 assets 已隨 skill 附帶 |
| SKL04E-0231–0233 | `短劇漫劇/short-drama-edit/references/sound-and-subtitles.md` | Remotion | 3 行 (L42–L51) | 否 | 字幕疊層 assets 已隨 skill 附帶 |
| SKL04E-0234–0264 | `短劇漫劇/short-drama-edit/scripts/edit_tool.py` | Remotion | 31 行 (L44–L1145) | 是 | 字幕疊層 assets 已隨 skill 附帶 |
| SKL04E-0265–0271 | `短劇漫劇/short-drama-edit/scripts/selftest.py` | Remotion | 7 行 (L353–L514) | 否 | 字幕疊層 assets 已隨 skill 附帶 |
| SKL04E-0084–0121 | `分鏡前期/character-consistency-assets/SKILL.md` | Style Image V8.2 | 8 行 (L12–L348) | 是 | — |
| SKL04E-0154–0158 | `分鏡前期/seedance2-0-prompt-README.md` | img.shields.io badge | 5 行 (L9–L13) | 否 | — |
| SKL04E-0188–0189 | `專業影視/video-shots/README.en.md` | img.shields.io badge | 2 行 (L1–L2) | 否 | — |
| SKL04E-0190–0191 | `專業影視/video-shots/README.md` | img.shields.io badge | 2 行 (L1–L2) | 否 | — |
| SKL04E-0192–0193 | `專業影視/video-sync/README.en.md` | img.shields.io badge | 2 行 (L1–L2) | 否 | — |
| SKL04E-0194–0195 | `專業影視/video-sync/README.md` | img.shields.io badge | 2 行 (L1–L2) | 否 | — |
| SKL04E-0005–0013 | `MV音樂/fashion-visual-mv-creator/SKILL.en.md` | 悠船 | 3 行 (L29–L90) | 是 | — |
| SKL04E-0016–0029 | `MV音樂/fashion-visual-mv-creator/SKILL.md` | 悠船 | 4 行 (L3–L92) | 是 | — |
| SKL04E-0032–0045 | `MV音樂/fashion-visual-mv-creator/SKILL.zh-Hans.md` | 悠船 | 4 行 (L3–L90) | 是 | — |

## 6. 安全限制確認（Section 8）

- ✅ 維持 297 個 Skill（本輪 0 檔案修改）
- ✅ 未刪任何作者/授權/來源（40 筆 meta.json license、2 筆 SOURCE.md、provenance 全保留）
- ✅ 未動 skillKey / templateUuid / content_access
- ✅ 未操作正式 DB、未動其他 worktree、未改 API/MCP contract
- ✅ 未批量搜尋取代（E5 才會，且需批准）

## 7. 等待裁決

1. 批准 M1（Lib Image → REACH Image，330 行）？
2. 批准 M2/M3（UNSUPPORTED_CAPABILITY 註記）？
3. M4 Style Image V8.2 的處理方式（併入 Midjourney 表述 / 標記 UNSUPPORTED / 保留）？
4. M5 badge 移除與否？
5. 批准後進入 E5（正文修改）→ E6（回歸測試）。

---

## 8. E5 執行紀錄（2026-12-05，依修正裁決）

**裁決變更**：M1/M2 由「Lib Image→REACH Image + 其餘標記 UNSUPPORTED」改為
**全 Lib 系列品牌前綴統一改 REACH**（純品牌適配，不查證底層模型，不留括註）。

### 8.1 名稱映射（已執行；非重疊 token 統計，基準 `08bdb6f` → `cf8d715`）

| 原名 | 新名 | 替換數 |
|---|---|---|
| Lib Image / LibImage / libimage / Lib image | REACH Image | 373 |
| Lib navo pro / Lib Navo Pro / LibNavo Pro | REACH Navo Pro | 32 |
| Lib navo / Lib Navo | REACH Navo | 6 |
| Lib nano2 / Lib Nano2 / LibNano 2 | REACH Nano2 | 22 |
| LibNano（獨立，無 2/pro 後綴） | REACH Nano | 0 |
| **合計（非重疊 token）** | | **433** |

> [!NOTE] 統計方法：以 `git diff 08bdb6f..HEAD -- skill/` 的 352 對刪除/新增行，
> 逐一以不重疊的 longest-first alternation 掃描基準行（一個 token 只計一次），
> 可由驗收方用同命令重算重現。COUNT-01 指出的 469 為疊代規則重複計數
> （`libimage` 同時命中 joined 與 spaced 規則），433 為非重疊值。

**合計**：74 個 Skill 檔案、352 對行變更、433 處非重疊品牌替換。
（含 4 處 CJK 邊界殘餘補救：`Lib Image標準畫質` 等，已計入 373 內）

### 8.2 驗證

- ✅ 逐行 diff 語意檢查：352 對 +/- 行，以批准映射重放後其餘文字 **100% 一致**（0 語意漂移；
  守衛測試 `test_body_unchanged_vs_base` 已固化此驗證，覆蓋全庫 297 檔）
- ✅ Lib 品牌殘餘：**僅 1 筆** PROVENANCE（chaoge-storyboard/meta.json source，裁決保護）
- ✅ 悠船：非 Lib 系列，保留為知識引用（1 檔）
- ✅ 零寬/全半形/分隔符混淆：0
- ✅ 297 Skill 全保留；meta.json license 40 筆、SOURCE.md、作者欄位全部完好
- ✅ 模型 ID / Provider ID / API Endpoint：0 處被改
- ✅ 白名單完好：王家衛(5)、Seedance(87)、Midjourney(26)、吉卜力(2) 等檔案數與掃描基準一致

### 8.3 測試修正（GUARD-02 修復，隨本輪提交）

- `test_skl04b2_regression.py::test_no_skill_references_rewritten`：
  原過濾條件 `"director" in f` 誤判 slug 含 `-director` 的 Skill 正文
  （`cel-shaded-pv-director`）；改為僅匹配 `data/` 專案資料路徑。
- `test_skl04a_name_alignment.py`（GUARD-02-01/02 完整重寫）：
  - **單向精確映射**：`test_body_unchanged_vs_base` 改為「基準（`08bdb6f`，固定 commit）
    正文套用 `SKL04E_BRAND_MAP` 後與現況**逐字元相等**」——取代先前
    「品牌詞折叠成 § 後比對」的寬鬆做法（該做法會放行錯誤映射與反向映射）。
  - **全庫覆蓋**：遍歷全部 297 個 SKILL.md，不再只比對名稱映射表的 28 筆。
  - **git 失敗即失敗**：`_git_show` 讀取失敗抛 `AssertionError`，不再回 None 靜默略過。
  - **拒絕案例 8 項**：錯誤映射、跨品牌、provenance 改寫、`--model` 參數跨品牌、
    刪行、漏空格（`REACHImage`）、反向映射全部被拒；9 組批准映射正向通過。

### 8.4 E6 回歸結果（證據：[skl04e_test_evidence_20261205.md](skl04e_test_evidence_20261205.md)）

| 套件 | 總數 | passed | failed | skipped |
|---|---|---|---|---|
| test_skl04*.py（SKL-04 回歸，含守衛 8 個拒絕案例） | 42 | 42 | **0** | 0 |
| 全套件 tests/（隔離環境，最終重跑 719 項） | 719 | 501 | **0** | 218 |
| Skill 載入（297 frontmatter + name + meta.json） | 297×2 | 594 | **0** | 0 |

- skipped 218 = 216 項 DB-gated 整合測試（--with-db 範圍，本輪**未驗證**，非 passed）+ 2 項無條件 skip
- 完整 stdout/stderr 與退出碼：[evidence/skl04e_final_suite_20261205.log](evidence/skl04e_final_suite_20261205.log)、[evidence/skl04e_guard_tests_20261205.log](evidence/skl04e_guard_tests_20261205.log)

**未 merge main**。SKL-05（Cangjie Capability Bundle）未提前執行。
