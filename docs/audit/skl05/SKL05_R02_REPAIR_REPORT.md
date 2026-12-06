# SKL-05-R02 定點修復報告

- 任務：修復第二輪 Codex 稽核確認的阻擋缺陷（F1–F6），不重新設計 Registry、不實作 Router Runtime。
- Base：`a1fb1545fb7edfd83fd6f91b02710aa0d56529ad`
- Rejected Candidate：`c493489d4d186e3d01cee223b1925438232a9971`（tree `ec5110166e322476e94a73acb7e59ad11bdec694`）
- 第二輪稽核證據：`codex-audits/skl05-pr01-second-round-audit-2026-12-06.md`（SHA256SUMS 於 `codex-audits/skl05-pr01-second-round-SHA256SUMS.txt`；本地核對全部 OK）

## 0. 第二輪阻擋缺陷 → 處置對照

| ID | 第二輪發現 | R02 處置 | 驗證 |
|---|---|---|---|
| F6-A | 負向測試 fixture 無污染控制組本身不能 PASS（23/25） | fixture 改為真實 `git clone --shared`，base 對齊 `change_manifest` 的 `4d003af`；每個案例先跑控制組，必須 exit 0 且零 FAIL，否則 `INVALID_FIXTURE` | `tools/skl05_negative_tests.py` |
| F6-B | `expect_fail` 對整份 stdout 搜 regex，PASS 行也可算命中 | 驗證器改輸出 `CHECK <id> <STATUS> <code>`；案例只比對 **FAIL 行**的 `(check_id, error_code)` | 同上 |
| F6-C | 案例 14/18/20 的 matched 來自 PASS 行 | 14 改由 `state.transition` 直接拒絕；18 改為不重建、直接比對 `stats.consistency`；20 改由 `gate.unknown_side_effects` 直接拒絕 | 見負向測試結果 |
| F6-D | ID/路徑綁定缺口：跨 Skill 引文可過 | 新增 `evidence.ownership`、`integrity.decisions_hashes`、`evidence.edge_scope` | `id_path_probe` 等價案例 #22/#23 |
| F6-E | Schema 只驗精簡 capability payload | `skill_schema.json` 新增 `decisions`/`trigger_document`/`relationship_document`/`conflict_document`；驗證器全量送入 | `schema.*` 四項 |
| F1-A | 3 條舊關係（#3/#5/#40）無有效處置 | 建立 `source/relation_dispositions.json`，63 條逐條唯一處置＋理由 | `relations.disposition_coverage` |
| F1-B | 同方向 4 組 pair 同時列兩種型別 | 逐一改為單一型別（`develop→write`、`produce→edit`、`video-prompts→produce` 僅 `sequential`；`novel-analyze→develop` 為 `prerequisite` + `sequential` 但方向不同） | `relations.dispositions` |
| F1-C | 規則書與正式資料矛盾 | 改寫 §3/§3-1/§4-1/§4-2，與正式資料一致 | 文件 |
| F2 | 生成報告敘述與資料不符（media unknown 的 side_effects 斷言） | builder 以交叉計數生成：**97 筆 media unknown 中 16 筆 side unknown present、81 筆沒有**（R02 現值；R01 時期為 48／8／40） | `generated/SKL05_PRECONDITION_12_REPORT.md:44` |
| F3 | `canghe-seedance-video` media 誤判 | 新增「腳本呼叫」「內建 `$imagegen`」「明確 REACH Image/Seedream/Seedance 生成」三類；同規則清查 7 筆 | `media_capability` |
| F4 | trigger 誤收範例/局部限制；router 理由一律「只交付提示詞」 | trigger 切分四語意（啟用／不適用／局部限制）；`execution_type_reason` 按實際職責 | `scope_limits` 83 筆 |
| F5 | 6 條 prerequisite 缺條件作用域 | 全部加 `condition`；schema 對 `prerequisite` 強制要求 | `relations.prerequisite_scope` |

## 1. 資料狀態（R02）

| 指標 | 第二輪稽核（c493489） | R02 |
|---|---|---|
| media_capability | no 220／partial 27／yes 2／unknown 48 | **no 139／partial 49／yes 12／unknown 97** |
| execution_type | atomic 65／workflow 174／router 3／unknown 55 | 同（router 3 不變） |
| verification_status | needs_review 296／unknown 1／verified 0 | **needs_review 284／unknown 13／verified 0**（未有人工簽核） |
| 關係邊 | 32 unique | 32 unique（sequential 14／prerequisite 6／delegates_to 10／alternative 2） |
| prerequisite 條件 | 無 | **6/6 都有 `condition`** |
| 63 條處置 | 3 缺、2 理由不對題 | **63/63 唯一處置＋理由** |
| scope_limits | 無 | **83 筆**（從 trigger 拆出） |
| auto_executable | 0 | 0（`blocked_unverified` 297） |

### 1.1 media 由 no 220 → 139 的原因

| 原因 | 筆數（約） |
|---|---|
| 腳本/內建入口直接生成（`canghe-seedance-video`、`novel-characters`、`xianxia-drama-planner` 等） | 7 |
| 「提示詞」被誤判為交付物（實際是輸入參數或指導文字） | 其餘 |

`unknown` 由 48 → 97 是因為規則收緊後，**沒看到明文呼叫或明文交付提示詞**的 Skill 一律維持 `unknown`，不做推測。

## 2. 驗證器新增的檢查（R02）

| check_id | error_code | 說明 |
|---|---|---|
| `evidence.ownership` | `E_EVIDENCE_FOREIGN_SKILL` | 證據引文存在於別的 Skill → 拒絕（第二輪核心缺口） |
| `integrity.decisions_hashes` | `E_HASH_MISMATCH` | decisions 的 `source_hash` 必須等於 extract |
| `evidence.edge_scope` | `E_EDGE_EVIDENCE_OUT_OF_SCOPE` | 邊證據只能來自兩端或該管線入口 |
| `relations.prerequisite_scope` | `E_PREREQUISITE_WITHOUT_CONDITION` | prerequisite 必須有 `condition` |
| `relations.disposition_coverage` | `E_DISPOSITION_UNCOVERED` | 63 條必須全覆蓋 |
| `relations.disposition_reasoned` | `E_DISPOSITION_UNMAPPED` | 每條都要有理由 |
| `relations.disposition_consistency` | `E_DISPOSITION_STALE` | 處置與現行資料一致 |
| `state.transition` | `E_UNKNOWN_TO_VERIFIED` | **直接**拒絕 verified 帶 unknown 欄位 |
| `state.pending` | `E_VERIFIED_WITH_PENDING_FIELDS` | verified 不得有待解欄位 |
| `state.human_review` | `E_VERIFIED_WITHOUT_HUMAN_REVIEW` | verified 需人工簽核 |
| `schema.decisions` / `.triggers` / `.relations` / `.conflicts` | `E_SCHEMA_*` | 四種正式物件全量送入 Schema |
| `stats.consistency` | `E_STATS_DRIFT` | 重跑 builder 比對 |

## 3. 未解項目（OPEN）

| # | 項目 | 原因 |
|---|---|---|
| O1 | `nanpin`/`nvpin` 的 `alternative` 雙側證據 | 目前以兩邊 description 的都寫「短劇編劇」為依據；尚需人工確認「輸出契約同型」 |
| O2 | `composable` 0 筆 | 缺單行可回指的輸入/輸出契約 |
| O3 | `execution_type=unknown` 55 筆 | 正文無路由宣告，也不足 6 個二級段落 |
| O4 | `media_capability=unknown` 97 筆 | 規則收緊後未見明文呼叫/交付；不推測 |
| O5 | `verified` 0 筆 | 無任何人工審查簽核（`source/human_reviews.json` 為空） |
| O6 | 跨分類近鄰 | 未重算詞袋相似度 |
| O7 | `dongtai-man-*` 是否存在跨 Skill 硬依賴 | 各支以原始劇本等輸入運作，未找到依賴證據；列為待覆核 |

## 4. Gate

| Gate | 值 |
|---|---|
| PRECONDITION_MERGE_GATE | 開發端完成；待 Codex 第三輪定點複審 |
| ROUTER_IMPLEMENTATION_GATE | **CLOSED**（未實作 Router） |
