# Character & Visual Bible（M0 草案）

- 狀態：M0 草案，待審查
- 現況：既有 plan 有 `cast[]`、`character_lock`、`/api/projects/<pid>/characters`（Studio 用）；Workbench 只在提示詞要求「同角色外觀一致」。沒有可重用的角色／風格實體。

---

## 1. Character

```jsonc
{
  "character_id": "chr_1a2b3c4d5e6f",
  "name": "林主持",
  "description": "產品發表會主持人",
  "appearance": {"age_range": "30-35", "gender_presentation": "female", "build": "…", "face": "…", "hair": "…"},
  "costume": [{"costume_id": "cos_main", "label": "發表會正裝", "description": "…", "default": true}],
  "personality": "沉穩、親切",
  "reference_images": [{"asset_version_id": "av_…", "view": "front|three_quarter|side|full_body", "approved": true}],
  "voice_profile": {"provider": "minimax", "voice_id": "female-shaonv", "speed": 1.0, "emotion": "", "clone_asset_id": null},
  "consistency_constraints": {
    "prompt_anchor": "Asian woman, early 30s, shoulder-length black hair, navy blazer",   // 每鏡 prompt 必含
    "negative": "different hairstyle, glasses",
    "lora": null, "ip_adapter_weight": null,
    "locked_fields": ["appearance", "costume"]
  },
  "provenance": {"kind": "creative", "source_refs": []},
  "revision": 3
}
```

規則：
- `prompt_anchor` 由使用者或 Agent 撰寫，Server 在組 prompt 時自動注入（不靠模型記憶）。
- `reference_images` 至少 1 張 `approved=true` 才允許作為 i2v／參考圖輸入；能力是否支援參考圖由 Model Registry 判斷。
- 真人肖像：參考圖來源必須是使用者上傳且勾選「已取得授權」；Agent 不可以網路圖片建立真人角色（無 URL 抓取，見 Package §7）。
- 跨專案重用：角色可「另存為範本」到 workspace 層（`data/director/_library/<workspace_id>/characters/`），引用時複製並記錄來源 `template_id@revision`。

## 2. Visual Bible

```jsonc
{
  "visual_bible_id": "vb_…",
  "visual_style": "企業紀錄片、自然寫實",
  "color_palette": [{"name": "品牌藍", "hex": "#1E4FA0"}, {"name": "暖白", "hex": "#F5F1E8"}],
  "lighting_style": "柔和三點光，低對比",
  "lens_preferences": {"primary_mm": [35, 50], "avoid": ["fisheye"]},
  "camera_language": ["slow dolly", "locked-off interview"],
  "aspect_ratio": "16:9",
  "fps": "24000/1001",                // 有理數字串，與 Timeline 一致
  "reference_assets": ["av_…"],
  "negative_constraints": ["text overlay", "watermark", "distorted hands"],
  "skill_refs": ["skr_…"],            // 例如電影攝影、VFX 類 Skill
  "revision": 2
}
```

## 3. Prompt 組裝順序（Server 端，確定性）

```
[Shot.prompt]
+ [每個出場 Character.consistency_constraints.prompt_anchor（含指定 costume）]
+ [Scene 描述摘要]
+ [VisualBible: visual_style, lighting_style, lens, palette 名稱]
+ [Skill 提供的模型專屬附加語（依 SkillReference 版本）]
negative = Shot.negative ∪ Character.negative ∪ VisualBible.negative_constraints
```

- 組裝結果的 sha256 記為 `prompt_hash` 寫入 DirectorArtifact，可重現。
- Skill 文字只在 Director 對話與「AI 改寫提示詞」時當系統提示；**組 prompt 時只用 Skill 中明確標示為 prompt 附加語的段落**（M3 定義 Skill 擴充欄位，未提供則不注入）。

## 4. Skill 來源、版本、引用

| 欄位 | 取得方式 |
|---|---|
| `slug` | `skill/<分類>/<slug>/` |
| `version` | `meta.json.version`（既有欄位） |
| `skill_key` | `meta.json.skillKey`（既有欄位，來源系統識別） |
| `content_sha256` | Server 計算 `SKILL.md` |
| 引用關係 | `SkillReference.applies_to`：`script|storyboard|prompt|camera|vfx` |

Skill 檔更新後，既有 SkillReference 不自動跟進；UI 提示差異並由使用者選擇升級。
