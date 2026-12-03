# 私有卡片與 Coverage Matrix

## 內容導航

- 卡片共通紀律
- Observation card schema
- Decision card schema
- 完全合成例子
- 題材 × 機制 coverage matrix

## 卡片共通紀律

卡片只儲存在維護者指定的隔離工作區。用隨機內部 ID、內容 hash 或抽象 locator 追溯證據；
不要在卡片之外複製整段劇本。觀察和解釋分欄，未知保持未知。一個專案要先通讀完整文字鏈再製卡，
不能把搜尋命中當作完整上下文。

`genre_axes` 描述題材、受眾承諾和情緒合同；`mechanism_axes` 描述實現機制，不把橋段名當機制。
`evidence` 記錄能複核的位置與觀察，不記錄可識別原文。`counterevidence` 即使為空也必須解釋尋找範圍。
先按專案實際存在的層還原 `version_refs`，只記錄讀到的版本引用，並把缺層放進 `missing_layers`；
再判斷每層記錄的 `source_role`：創作來源、
派生投影、修改請求、執行任務或結果證據不能互相冒充。`creator_overrides` 單列，避免把創作者的明確取捨
誤讀成系統規律。提示詞存在、任務成功或提交次數只說明
流程活動，不能填進 `observation_evidence` 冒充效果證明。

`observation_kind` 與證據必須配套，而不是任選標籤：純文字鏈固定為 `none`；輸入參考觀察使用
`input_reference`；生成結果觀察使用 `generated_result`。後兩者必須把 `evidence_mode` 寫成
`creator_reported` 或 `authorized_media_inspection` 並填寫對應的 `observation_evidence`；沒有這份證據時
退回 `none`，只能提出文字風險，不能進入生產校準。這裡的 `media_observed` 專指**制卡的 maintainer
agent 自身**是否看過媒體；本 skill 只消費文字鏈，因此始終為 `false`。創作者或另一個獲授權觀察者
是否看過媒體，寫在 `observer_report.observer_media_observed` 並明確歸因，不能借此聲稱本 agent 看過。
一張卡不能混合輸入參考與生成結果觀察；一條提示詞同時承擔多個職責時也分卡記錄，避免把
identity、style、composition 等責任壓成一個含糊的 `prompt_role`。

## Observation card schema

```yaml
card_type: observation_card
card_id: obs-internal-id
source_project_ref: opaque-project-ref
chain_read:
  available_layers: [brief, story, episode_map, screenplay, assets, continuity, image_prompt_text, storyboard_text, video_prompt_text, review]
  missing_layers: []
  version_refs:
    - layer: screenplay
      ref: opaque-version-ref
    - layer: storyboard_text
      ref: opaque-version-ref
  creator_overrides: [bounded-override-or-none]
genre_axes:
  surface_genre: abstract-label
  audience_promise: abstract-promise
  emotional_contract: abstract-contract
production_axes:
  production_form: abstract-form-or-unknown
  visual_style_axes: [observable-shape-material-light-or-motion-axis]
  scene_function: abstract-scene-function
  prompt_role: identity | geography | composition | style | state | action | performance | camera | sound | none
mechanism_axes: [mechanism-label]
observation:
  setup_state: what-the-audience-can-understand
  pressure_or_question: dramatic-problem
  character_action: playable-action
  information_change: audience-state-change
  turn_or_payoff: observable-dramatic-result
  downstream_translation: how-text-production-layers-preserve-or-alter-intent
evidence:
  direct_observations:
    - locator: opaque-layer-and-record-ref
      source_role: creative_source | derived_projection | revision_request | execution_task | input_reference_observation | generated_result_observation | other_result_evidence
      note: paraphrased-observation-without-source-wording
  agent_interpretation: bounded-causal-reading
  unknowns: []
```

共通頭部的 `evidence.direct_observations` 只記錄文字、記錄版本和層間投影鏈；媒體尾段裡的
`observation_evidence.direct_observations` 只記錄授權觀察者在所列區域或時間段實際看見/聽見的現象。
不要把同一句發現複製到兩處，也不要用後者儲存任務狀態、提示詞摘要或因果解釋。

在上述共通頭部後，按實際證據**恰好選擇下面一個完整尾段**，不要追加到另一個尾段，也不要保留
重複 YAML key。允許的取值關係是
`evidence_mode: none | creator_reported | authorized_media_inspection`。

### none evidence fragment

```yaml
media_observed: false
observation_kind: none
evidence_mode: none
limitations: [text-only-chain-does-not-prove-rendered-result]
counterevidence:
  searched: what-was-checked
  findings: []
  alternate_explanations: []
privacy:
  contains_source_wording: false
  contains_identifiers: false
  public_eligible: false
confidence: tentative | supported | conflicted
```

純文字卡不建立一組全空的媒體欄位。

### generated_result evidence fragment

```yaml
media_observed: false
observation_kind: generated_result
evidence_mode: creator_reported | authorized_media_inspection
observer_report:
  observer_ref: opaque-creator-or-authorized-observer
  observer_media_observed: true
observation_evidence:
  observed_media_ref: bounded-media-locator
  prompt_or_spec_refs: [exact-versioned-record-ref]
  reference_slot_conditions: [stable-slot-id-order-and-ref-set]
  production_configuration: bounded-project-configuration-or-unknown
  bounded_regions_or_intervals: [what-was-actually-observed]
  direct_observations: [creator-attributed-or-inspector-observation]
  limitations: [unseen-or-uncertain-content]
  valid_only_for: exact-project-prompt-reference-and-configuration-versions
counterevidence:
  searched: what-was-checked
  findings: []
  alternate_explanations: []
privacy:
  contains_source_wording: false
  contains_identifiers: false
  public_eligible: false
confidence: tentative | supported | conflicted
```

### input_reference evidence fragment

```yaml
media_observed: false
observation_kind: input_reference
evidence_mode: creator_reported | authorized_media_inspection
observer_report:
  observer_ref: opaque-creator-or-authorized-observer
  observer_media_observed: true
observation_evidence:
  observed_media_ref: bounded-media-locator
  input_reference_refs: [exact-versioned-reference-record-ref]
  bounded_regions_or_intervals: [what-was-actually-observed]
  direct_observations: [creator-attributed-or-inspector-observation]
  limitations: [occlusion-resolution-or-unseen-content]
  valid_only_for: exact-reference-version
counterevidence:
  searched: what-was-checked
  findings: []
  alternate_explanations: []
privacy:
  contains_source_wording: false
  contains_identifiers: false
  public_eligible: false
confidence: tentative | supported | conflicted
```

## Decision card schema

```yaml
card_type: decision_card
decision_id: dec-internal-id
observation_refs: [obs-internal-id]
candidate_claim:
  problem: transferable-dramatic-or-production-problem
  heuristic: conditional-option-not-command
  expected_observable_effect: text-level-effect
  preserve_set: [upstream-fact-or-non-target-field]
classification: bounded_pattern | craft_option | rejected_generalization | conflict_pending
applies_when:
  genre_axes: [abstract-axis]
  audience_state: required-state
  character_state: required-state
  production_constraints: [text-production-constraint]
fails_or_changes_when:
  counterexample_refs: [obs-counterexample-id]
  warning_signals: [signal]
  alternatives: [alternative-mechanism]
conflicts:
  competing_claims: []
  resolution_or_open_question: explanation
sampling_role:
  matrix_cells: [genre-axis-x-mechanism-axis]
  next_contrast_to_read: abstract-sampling-intent
decision:
  status: hold | synthesize | narrow | reject | propose
  rationale: semantic-judgment-not-frequency
review:
  reviewer_ref: null
  reviewed_at: null
  notes: []
```

## 完全合成例子

下例由零構造，只演示抽象層級，不對應任何來源專案：

```yaml
card_type: observation_card
card_id: obs-synthetic-001
source_project_ref: synthetic-only
chain_read:
  available_layers: [brief, story, episode_map, screenplay, assets, continuity, image_prompt_text, storyboard_text, video_prompt_text, review]
  missing_layers: []
  version_refs:
    - layer: project
      ref: synthetic-project-v1
    - layer: screenplay
      ref: synthetic-script-v1
    - layer: storyboard_text
      ref: synthetic-board-v1
  creator_overrides: [none]
genre_axes:
  surface_genre: community-workplace-comedy
  audience_promise: overlooked-newcomer-earns-agency
  emotional_contract: embarrassment-turns-into-earned-recognition
mechanism_axes: [public-misreading, delayed-capability-proof]
observation:
  setup_state: the-audience-knows-the-newcomer-notices-a-routing-error
  pressure_or_question: speaking-up-risks-looking-incompetent
  character_action: the-newcomer-quietly-reroutes-one-delivery
  information_change: coworkers-see-the-result-before-the-reason
  turn_or_payoff: ridicule-reverses-only-after-a-specific-consequence
  downstream_translation: shots-preserve-who-knows-what-and-prompts-stage-the-action-before-the-reaction
evidence:
  direct_observations:
    - locator: synthetic-screenplay-scene-03
      source_role: creative_source
      note: action-causes-visible-result-before-explanation
  agent_interpretation: withholding-the-reason-keeps-the-proof-dramatic-rather-than-verbal
  unknowns: [whether-a-warmer-genre-needs-a-softer-public-reaction]
media_observed: false
observation_kind: none
evidence_mode: none
limitations: [synthetic-text-only-example]
counterevidence:
  searched: synthetic-alternate-scene
  findings: [early-explanation-removes-the-misreading-but-improves-closeness]
  alternate_explanations: [specific-consequence-may-matter-more-than-information-order]
privacy:
  contains_source_wording: false
  contains_identifiers: false
  public_eligible: false
confidence: tentative
```

對應 decision card 應把結論限定為一個可選機制：當觀眾已理解人物能力、場內人物仍誤讀、且後果能被表演時，
可先呈現行動後果再解釋原因；若題材承諾親密協作或誤讀會破壞人物好感，就改用共同發現。不得寫成
“逆襲題材必須延遲解釋”。

## 題材 × 機制 coverage matrix

矩陣每一格使用以下記錄，不用計數替代判斷：

```yaml
cell_id: genre-axis-x-mechanism-axis
genre_and_promise: abstract-genre-plus-audience-promise
mechanism: dramatic-or-production-mechanism
supporting_observation_refs: []
opposing_observation_refs: []
boundary_notes: []
conflicts_or_alternatives: []
chain_gaps: []
confidence: empty | tentative | supported | conflicted
next_sample_intent: contrast-or-gap-to-seek
```

選樣儀表可以顯示各軸是否為空、哪些專案鏈缺層、哪些卡片互相沖突；它只能觸發下一輪定性閱讀。
禁止把格內專案數、題材佔比、評分均值或高頻詞直接轉換成寫作公式、強制閾值或品質排序。
