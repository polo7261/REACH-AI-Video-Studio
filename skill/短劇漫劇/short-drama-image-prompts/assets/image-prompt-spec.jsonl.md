# `image-prompt-specs.jsonl` 填寫模板

首行是 `sources` 宣告記錄，之後每行一個候選規格物件，用於接受前預覽；示例值不是預設答案。刪除不適用欄位，不要新增
媒體任務、供應商或介面欄位。上游引用預設繫結準確的已接受快照；只有與本物件同次釋出的目標才寫
`authority:candidate`。物件接受狀態由事務生命週期記錄，不能靠改狀態字樣偽造。

## 首行：`sources` 宣告

本檔案用到的每個上游快照在這裡宣告一次，鍵取產物檔名（`characters`、`looks`、`props`），
在本檔案內唯一且穩定：

```json
{
  "record_type": "sources",
  "schema_version": "1.0.0",
  "sources": {
    "<identity-owner>": {
      "owner": "short-drama-assets",
      "artifact": "設定集/<identity-owner-file>.jsonl"
    },
    "<variant-owner>": {
      "owner": "short-drama-assets",
      "artifact": "設定集/<variant-owner-file>.jsonl"
    },
    "props": {
      "owner": "short-drama-assets",
      "artifact": "設定集/props.jsonl"
    },
    "<reference>": {
      "owner": "<reference-owner>",
      "artifact": "<project-relative-reference-record>"
    },
    "<edit-target>": {
      "owner": "short-drama-image-prompts",
      "artifact": "<精確目標>"
    }
  }
}
```

引用用 `src` 指向宣告鍵，再寫本條引用自己的 `record_id` 和 `field`：
`{"src": "<identity-owner>", "record_id": "CHAR-<id>"}`。

## 規格行

```json
{
  "spec_id": "IMG-<stable-id>",
  "status": "candidate",
  "purpose": "character_sheet | location_plate | prop_plate | look_state_variant | edit_delta",
  "asset_binding": {
    "identity_ref": {
      "src": "<identity-owner>",
      "record_id": "CHAR/LOC/PROP-<id>"
    },
    "variant_ref": {
      "src": "<variant-owner>",
      "record_id": "LOOK/VIEW/PSTATE-<id>"
    }
  },
  "source_refs": [
    {
      "src": "<identity-owner>",
      "record_id": "<record>",
      "field": "/<field>",
      "role": "identity_anchor | variant_delta | geography | scale | text_policy"
    }
  ],
  "reference_bindings": [
    {
      "slot_id": "REF-<stable-slot>",
      "order": 1,
      "artifact_ref": {
        "src": "<reference>",
        "record_id": "<accepted-reference-record>"
      },
      "role": "composition",
      "may_control": [
        "<本次允許借用的構圖事實>"
      ],
      "must_not_control": [
        "<身份/內容/文字/狀態等禁入事實>"
      ],
      "admission_status": "unverified | creator_described | visually_inspected",
      "reference_observation_ref": null,
      "unresolved_risks": [
        "<沒有觀察證據時保留的文字/水印/裁切風險>"
      ]
    }
  ],
  "recipe": {
    "name": "<type-recipe>",
    "version": "<suite recipe version>"
  },
  "intent": {
    "reuse_job": "<這張參考圖後續保持什麼>",
    "audience": "<使用者/階段>"
  },
  "identity_or_form_anchors": [
    "<穩定、可見、可比較的錨點>"
  ],
  "variant_deltas": [
    {
      "field": "<變化物件>",
      "observable_change": "<位置/範圍/結果>",
      "valid_range": "<接受的有效範圍>"
    }
  ],
  "composition": {
    "view": "<觀察方向/視圖>",
    "framing": "<主體佔比或板式>",
    "orientation": "<方向定義>",
    "scale_relation": "<尺度參照>",
    "spatial_relations": [
      "<錨點之間的關係>"
    ]
  },
  "appearance": {
    "materials": [
      "<識別所需材質>"
    ],
    "palette": "<主次色關係>",
    "lighting": "<光源、方向、用途>",
    "atmosphere": "<有事實依據的氣氛>"
  },
  "background": {
    "policy": "clean | contextual | empty_stage",
    "details": "<背景與允許出現內容>"
  },
  "text_handling": {
    "source_policy_ref": {
      "src": "props",
      "record_id": "PROP-<id>",
      "field": "/text_policy"
    },
    "source_mode": "exact_readable | graphic_only | no_readable_text | pending_creator_text",
    "render_treatment": {
      "mode": "readable | symbolic | blank | postproduction",
      "surface": "<承載面>",
      "exact_text": "<僅 readable 且來自接受源時填寫>",
      "layout_or_reserved_area": "<方向/區域/行數>"
    },
    "mapping_rationale": "<為何本次呈現保持 source policy>"
  },
  "constraints": [
    "<必須出現/保持>"
  ],
  "negative_constraints": [
    "<僅當前高風險且不矛盾的排除>"
  ],
  "edit": {
    "changes": [
      "<有邊界變化>"
    ],
    "preserve": [
      "<身份/構圖/光線/未影響區域>"
    ],
    "continuity_impact": "<影響的 accepted variant/binding 或 none>",
    "target_ref": {
      "src": "<edit-target>",
      "record_id": "IMG-<target-id>",
      "field": "/generic_prompt"
    },
    "entity_or_region": "<區域>"
  },
  "creator_overrides": [
    {
      "rule_id": "<IMG-*>",
      "choice": "<覆蓋選擇>",
      "rationale": "<原因>"
    }
  ],
  "generic_prompt": "<從本規格渲染的可複製通用提示詞>",
  "derivation": {
    "renderer": "generic-markdown"
  },
  "provenance": "creator_project"
}
```


複製後按 `purpose` 刪除不適用欄位和懸空引用，`sources` 只保留仍被引用的鍵。Look Development 不使用本超集模板，改讀
[`lookdev-frame-spec.jsonl.md`](lookdev-frame-spec.jsonl.md)，避免普通人物、地點和道具規格載入
風格幀專屬欄位。
每條參考只宣告一個用途，多參考的 `slot_id` 穩定且 `order` 顯式。型別取捨、文字政策與
參考准入由技能按 `references/common-recipe.md` 判斷。候選與已接受物件分開發布；自然語言修改先形成
候選和內容差異，不直接覆蓋原記錄。
