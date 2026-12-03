# 去標識 Promotion Ledger

Promotion ledger 記錄“哪項公共規則為什麼被晉升、縮窄、暫緩或退休”，讓維護者能複核
匿名評測、定位準確公共 diff 並回滾。它不是私有證據摘要，也不是排行榜。

## 記錄邊界

- 不得記錄私有來源定位、連線資訊、專案/人物名稱、原句、稀有設定組合或私有卡片引用。
- 只引用完全合成的任務、匿名輸出、公共 skill 版本和獨立 verdict；原始私有證據繼續留在
  授權隔離區，不進入 ledger。
- 不能用指令碼給創作品質打分。指令碼只能計算 hash、檢查欄位和隔離；題材適配、人物行動、
  製作翻譯、邊界判斷與模板感由 fresh agent 產出、independent reviewer 閱讀說明。
- `hold` 與 `retire` 同樣記錄，不能只保留成功故事。沒有可複核的匿名產物時不得寫
  `promotion`，只能補齊證據或保持 `hold`。

## 每個事件的最小形狀

```yaml
event_version: 1
event_id: public-safe-random-id
rule_id: STY-or-other-public-rule-id
decision: promotion | narrow-and-retest | hold | retire
claim_scope: conditional-public-claim-with-applies-and-fails-boundaries
public_change:
  public_diff_hash: sha256-of-reviewed-public-diff
  baseline_skill_hash: sha256-of-anonymous-baseline-package
  candidate_skill_hash: sha256-of-anonymous-candidate-package
evaluation:
  synthetic_task_refs:
    - task_id: synthetic-task-id
      input_hash: sha256
      coverage_role: claimed-context | boundary | counterexample | transfer
  baseline_output_hashes: [sha256]
  candidate_output_hashes: [sha256]
  executor_context_refs:
    - arm: anonymous-arm-a
      context_ref: runtime-context-id
      fresh: true
    - arm: anonymous-arm-b
      context_ref: runtime-context-id
      fresh: true
review:
  reviewer_context_ref: independent-runtime-context-id
  independent: true
  verdict: promotion | narrow-and-retest | hold | retire
  evidence_summary: public-safe-comparison-of-specific-output-behavior
  counterexample_result: handled | overapplied | inconclusive
privacy:
  synthetic_only: true
  source_wording_present: false
  private_locator_present: false
rollback:
  supersedes: prior-event-id-or-null
  revert_target: public-commit-or-diff-hash
  retire_trigger: observed-overreach-no-gain-or-new-counterexample
```

## 寫入與複核

先凍結 synthetic input、兩個匿名 skill 包和輸出 hash，再由不瞭解匿名對映的 reviewer 完成
逐項比較。揭盲後才寫版本對映和 `verdict`。Ledger 行可以進入維護者受控的可版本化記錄，
但原始輸出是否公開由隱私檢查決定；只有 hash 不能替代 reviewer 的證據說明，也不能證明
上下文確實 fresh。

公共 reference 變更、rubric、synthetic fixture 與 ledger 事件必須指向同一條件式 claim。
若後續證據要求縮窄，新增 superseding 事件並保留舊決定；不要原地改寫歷史。執行回滾時，
先撤銷準確公共 diff，再讓受影響規則和 fixture 指向新事件，最後用新的匿名任務重跑審查。
