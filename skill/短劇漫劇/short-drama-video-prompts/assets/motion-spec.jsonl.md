# `motion-specs.jsonl` 填寫模板

檔案第一行是 `sources` 宣告：每個上游快照在這裡寫一次 `owner`、`artifact` 和已接受的
`artifact`，後面的記錄用它的 key 引用。key 用產物檔名派生的短小寫名字，在本檔案內穩定且唯一。
本階段插入的片段（[`performance.fragment.json`](performance.fragment.json)、
[`coverage-scope.fragment.json`](coverage-scope.fragment.json)）落進同一個檔案，它們用到的 key
也在這裡宣告。

```jsonl
{"record_type":"sources","schema_version":"1.0.0","sources":{"shots":{"owner":"short-drama-storyboard","artifact":"劇集/<EP>/storyboard/shots.jsonl"},"keyframes":{"owner":"short-drama-storyboard","artifact":"劇集/<EP>/storyboard/keyframes.jsonl"},"screenplay-index":{"owner":"short-drama-write","artifact":"劇集/<EP>/screenplay-index.jsonl"},"characters":{"owner":"short-drama-assets","artifact":"設定集/characters.jsonl"},"short-drama":{"owner":"creator","artifact":"short-drama.json"}}}
```

其後每行一個候選運動規格物件。引用寫 `src` 加它指向的記錄 `record_id` 或欄位 `field`；
`boundary_refs` 只讀，候選狀態屬於本運動規格，不向已經接受的上游引用傳播。不要加入
`duration_override`、`end_override` 或 `next_shot_write`。以下字串只說明怎樣填寫，
不是固定答案。

```json
{
  "motion_id": "MOTION-<stable-id>",
  "status": "candidate",
  "shot_ref": {
    "src": "shots",
    "record_id": "SHOT-<id>"
  },
  "keyframe_ref": {
    "src": "keyframes",
    "record_id": "KEY-<id>"
  },
  "production_profile_ref": {
    "src": "short-drama",
    "field": "/creator_authority/production_profile"
  },
  "boundary_refs": {
    "duration": {
      "src": "shots",
      "record_id": "SHOT-<id>",
      "field": "/duration_seconds",
      "value_seconds": 0.0
    },
    "start": {
      "src": "shots",
      "record_id": "SHOT-<id>",
      "field": "/start_boundary"
    },
    "primary_transition": {
      "src": "shots",
      "record_id": "SHOT-<id>",
      "field": "/primary_transition"
    },
    "end": {
      "src": "shots",
      "record_id": "SHOT-<id>",
      "field": "/end_boundary"
    },
    "next_start": {
      "src": "shots",
      "record_id": "SHOT-<next-id>",
      "field": "/start_boundary",
      "access": "comparison_only"
    }
  },
  "reference_bindings": [
    {
      "slot_id": "REF-<stable-slot>",
      "order": 1,
      "artifact_ref": {
        "src": "keyframes",
        "record_id": "KEY-<id>"
      },
      "role": "start_frame | continuity_video | actual_tail_frame",
      "may_control": [
        "<本鏡 accepted 起始構圖與可見狀態>"
      ],
      "must_not_control": [
        "<尚未發生的動作/終態/無權威文字>"
      ],
      "admission_status": "unverified | creator_described | visually_inspected",
      "reference_observation_ref": null,
      "unresolved_risks": [
        "<沒有觀察證據時保留的文字/水印/裁切風險>"
      ]
    }
  ],
  "start_anchor": {
    "pose_balance": "<僅運動必需>",
    "gaze": "<目標>",
    "hands": {
      "left": "<狀態>",
      "right": "<狀態>"
    },
    "held_props": [
      "<exact binding + hand>"
    ],
    "spatial_relations": [
      "<與行動物件的關係>"
    ]
  },
  "ordered_subject_motion": [
    {
      "order": 1,
      "actor": "<asset binding>",
      "trigger": "<accepted cue>",
      "action": "<可見動作>",
      "direction_or_path": "<方向/路徑>",
      "object_or_contact": "<物件/接觸>",
      "result": "<階段結果>",
      "timing": {
        "mode": "relative | explicit",
        "value": "<順序詞或秒區間>"
      }
    }
  ],
  "camera": {
    "behavior": "locked | move | transition",
    "motivation": "reveal | pressure | alignment | relationship | transition | deliberate_stillness",
    "intervals": [
      {
        "range": "<相對階段或秒區間>",
        "mode": "<lock/pan/tilt/dolly/handheld/follow>",
        "path_tempo": "<方向/節奏>",
        "endpoint": "<在 accepted framing/boundary 內>"
      }
    ]
  },
  "environment_motion": [
    {
      "element": "<已有環境元素>",
      "motion": "<有劇情意義的變化>",
      "cause": "<連續性/主體動作>"
    }
  ],
  "audio": [
    {
      "source_ref": {
        "src": "screenplay-index",
        "record_id": "BLK-<EP>-<SC>-D<nn>"
      },
      "speaker_ref": {
        "src": "characters",
        "record_id": "CHAR-<id>"
      },
      "voice_direction_ref": {
        "src": "characters",
        "record_id": "CHAR-<id>",
        "field": "/voice_direction"
      },
      "kind": "dialogue | VO | OS | SFX | ambience | music",
      "exact_text": "<僅 source 有文字時逐字引用>",
      "delivery_or_spatial_intent": "<不改文字的表演/聲源/層級>",
      "timing": "<相對階段或秒區間>"
    }
  ],
  "timing_plan": {
    "mode": "relative | explicit",
    "phases": [
      "<階段、overlap 與 landing 空間>"
    ],
    "declares_overlap": false,
    "declared_total_or_endpoint_seconds": 0.0
  },
  "end_report": {
    "projection": {
      "pose": "<reported>",
      "position": "<reported>",
      "gaze": "<reported>",
      "hands": "<reported>",
      "held_props": "<reported>",
      "visible_state": "<reported>"
    },
    "comparison": "match | mismatch | unrealized",
    "differences": []
  },
  "reference_frame_economy": {
    "frame_carries": [
      "appearance",
      "composition",
      "base lighting"
    ],
    "repeated_for_motion_only": [
      "<hand/prop/path 等必要區域性>"
    ]
  },
  "creator_overrides": [
    {
      "rule_id": "<VID-*>",
      "choice": "<覆蓋>",
      "rationale": "<理由>"
    }
  ],
  "generic_prompt": "<把本規格渲染成一段只含要拍出來的畫面的交付文字：從已接受起點的姿態與持物說起，逐條寫動作、接觸、攝影機行為與終點狀態；不寫鏡頭/記錄 ID、規則 ID、狀態詞、工藝備註與成段否定羅列；寫滿的樣子見 references/production-prompt-grammar.md>",
  "derivation": {
    "recipe_version": "<version>"
  },
  "provenance": "creator_project"
}
```


運動規格**不帶指回交付容器的引用**。依賴方向只有一條：容器 → 運動規格 → 鏡頭。兩端在各自
`sources` 裡互相宣告對方會形成環——依賴方向必須單向，
永遠得不到可釋出的穩定快照。要找某個鏡頭屬於哪個容器，從容器記錄的 `members[]` 反查，不在本檔案裡
存副本。容器記錄見 [delivery-container.jsonl.md](delivery-container.jsonl.md)。

預設 master 不重複 `purpose_ref` 或 `coverage_scope`：鏡頭目的、場次計劃與原文覆蓋從準確
`shot_ref` 及其上游讀取。只有 pickup/alternate 才按
[motion-recipe.md](../references/motion-recipe.md) 增加 `coverage_scope`，記錄相對母版的補充、保留與去向。
`boundary_refs` 只保留結構校驗需要的 duration/start/end/next-start 精確欄位投影，不再重複鏡頭目的、
場次計劃或原文職責；刪除它前必須先讓 timing 與 continuity 校驗器能從 `shot_ref` 安全解析同一快照。

普通記錄省略 `performance_arcs[]` 與 `attention_handoffs[]`；存在可見表演變化或注意交接時，按
[`performance.fragment.json`](performance.fragment.json) 插入完整欄位。空鏡、道具細節、純空間
轉場和只有物理動作的鏡頭不編造 arc。多參考的 `slot_id` 穩定且 `order` 唯一。
`reported_end` 只作比較；末鏡沒有真實下一鏡時改用
`next_start_locator`。附加參考為空時使用空陣列；對白說話者與聲音方向只有在已接受引用存在時才填寫。
母版、補拍和替代關係保留在同一規格檔案內，替代決定由審查結論擁有。具體取捨按
`references/motion-recipe.md` 與 `references/review-and-fixtures.md` 判斷。
