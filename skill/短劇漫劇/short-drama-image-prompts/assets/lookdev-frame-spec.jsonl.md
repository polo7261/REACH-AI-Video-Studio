# `lookdev-frame` 填寫模板

只在 `purpose: lookdev_frame` 時讀取。首行是 `sources` 宣告記錄，之後每行一個候選風格幀規格；它投影已接受視覺方向，
不替普通人物、地點、道具規格增加欄位。刪除當前測試軸不需要的可選項。

## 首行：`sources` 宣告

本檔案用到的每個上游快照在這裡宣告一次，鍵取產物檔名，在本檔案內唯一且穩定。視覺方向與
製作形態同出於 `short-drama.json`，共用一個鍵：

```json
{
  "record_type": "sources",
  "schema_version": "1.0.0",
  "sources": {
    "short-drama": {
      "owner": "creator",
      "artifact": "short-drama.json"
    },
    "<identity-owner>": {
      "owner": "short-drama-assets",
      "artifact": "設定集/<identity-owner-file>.jsonl"
    },
    "<variant-owner>": {
      "owner": "short-drama-assets",
      "artifact": "設定集/<variant-owner-file>.jsonl"
    },
    "screenplay-index": {
      "owner": "short-drama-write",
      "artifact": "劇集/<EP>/screenplay-index.jsonl"
    },
    "<reference>": {
      "owner": "<reference-owner>",
      "artifact": "<project-relative-reference-record>"
    }
  }
}
```

引用用 `src` 指向宣告鍵，再寫本條引用自己的 `record_id` 和 `field`。

## 規格行

```json
{
  "spec_id": "LOOKDEV-<stable-id>",
  "status": "candidate",
  "purpose": "lookdev_frame",
  "lookdev_axis": "character_expression | core_location | high_pressure_scene",
  "direction_ref": {
    "src": "short-drama",
    "field": "/creator_authority/visual_direction/choices/look_development"
  },
  "production_profile_ref": {
    "src": "short-drama",
    "field": "/creator_authority/production_profile"
  },
  "subject_bindings": [
    {
      "identity_ref": {
        "src": "<identity-owner>",
        "record_id": "CHAR/LOC/PROP-<id>"
      },
      "variant_ref": {
        "src": "<variant-owner>",
        "record_id": "LOOK/VIEW/PSTATE-<id>"
      },
      "role": "expression_subject | location | pressure_actor | evidence"
    }
  ],
  "story_context_refs": [
    {
      "src": "screenplay-index",
      "record_id": "BLK-<EP>-<SC>-<kind><nn>",
      "field": "/<exact-source-field-if-needed>",
      "role": "scene_heading | action | dialogue | information_permission | story_state"
    }
  ],
  "reference_bindings": [
    {
      "slot_id": "REF-<stable-slot>",
      "order": 1,
      "artifact_ref": {
        "src": "<reference>",
        "record_id": "<stable-record-id>"
      },
      "role": "style",
      "may_control": [
        "<色彩層級/材質處理/陰影邊緣/景深傾向/畫面密度>"
      ],
      "must_not_control": [
        "<角色身份/固定地理/劇情狀態/人數/持物/道具文字>"
      ],
      "admission_status": "unverified | creator_described | visually_inspected",
      "reference_observation_ref": null,
      "unresolved_risks": []
    }
  ],
  "test_question": "<本幀要暴露哪一種視覺方向風險>",
  "stable_visual_rules": [
    "<跨測試軸必須保留的可觀察規則>"
  ],
  "allowed_variation": [
    "<本場允許變化的光比/冷暖/留白/密度>"
  ],
  "composition_and_state": "<只寫當前代表幀需要的構圖、空間與劇情狀態>",
  "appearance": {
    "materials": [
      "<材質處理>"
    ],
    "palette": "<色彩層級>",
    "lighting": "<光源邏輯與陰影邊緣>",
    "depth_or_density": "<景深/畫面密度>"
  },
  "constraints": [
    "<必須保持的身份、地理、文字與資訊許可權>"
  ],
  "generic_prompt": "<只含可被畫出的自然表述，語言按 #/format/prompt_language，不含欄位名/hash/審查話術>",
  "derivation": {
    "renderer": "generic-markdown"
  },
  "provenance": "creator_project"
}
```

人物與地點測試沒有劇情職責時刪除 `story_context_refs` 及其 `sources` 鍵；高壓力場景必須保留真實 `BLK-…`
來源。單主體也使用一項 `subject_bindings[]`，不再與 `asset_binding` 二選一。無參考媒體時
`reference_bindings` 為空；多參考的 `slot_id` 穩定、`order` 唯一。
