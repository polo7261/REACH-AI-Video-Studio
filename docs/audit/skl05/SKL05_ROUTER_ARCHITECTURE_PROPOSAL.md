# SKL-05 Router 架構提案（不實作）

- 狀態：**PROPOSAL ONLY**。本文件不授權實作；實作需所有者核准。
- 基線：`a1fb154`；資料基礎為前置 1／2 的 297 筆結構化資料

## 0. 前提事實（來自現況核對）

| 事實 | 證據 |
|---|---|
| 目前無自動選取機制 | `SKL04_FINDINGS.md` §ARCH-SKL-001（`RECORDED_NOT_IMPLEMENTED`） |
| Skill 由使用者指定 | `app.py:2956` 僅驗 `[a-z0-9\-]+` 與存在性；空值即清空 |
| description 不參與決策 | 現僅作 UI 顯示 |
| `short-drama` 是路由型 Skill | 正文「本技能負責專案初始化、跨階段路由、製作形態與 Dashboard」 |

## 1. 三種 Router 架構

| 維度 | A. Rule-based | B. Semantic | C. Hybrid（建議） |
|---|---|---|---|
| 準確性 | 高（對已建規則）、低（未覆蓋描述） | 中高（語意泛化） | 高（規則擋硬性條件＋語意覆蓋長尾） |
| 可重現性 | **完全可重現** | 低（模型/版本/溫度影響） | 中（規則層可重現；語意層需固定模型版本） |
| Token 成本 | 0 | 每路由 1 次呼叫（~1–3k tokens） | 命中規則 0；未命中才呼叫 |
| 延遲 | <5ms | 300–1500ms | 5ms（命中）/ 1s（未命中） |
| 測試能力 | 高（可對 297 筆做確定性回歸） | 低（需容忍非確定性） | 中高（規則層可硬測） |
| 安全性 | 高（無外送） | 中（描述外送第三方） | 中高（可設計為本地或僅送最小片段） |
| 維護成本 | 中（規則需隨 Skill 增加更新） | 低（但每 Skill 需好描述） | 中（規則僅覆蓋硬限制） |

**建議 C（Hybrid）**：現有 297 筆資料已足夠支撐規則層（`execution_type`、`media_capability`、`side_effects`、`io_capability`、`prohibited_actions`、`prerequisite`），語意層僅處理規則未命中時的最後一哩；且 `media_capability=unknown` 或 `side_effects.unknown=present` 的 Skill 必須由規則層強制攔截（**不得交給語意層猜**）。

> R01 註記：原提案以 `generates_media` 單一欄位為判準；R01 起改為 `execution_gate`（三通道：`media_capability`、`io_capability`、`side_effects`），非媒體寫入與啟動服務都能攔下。

## 2. 三種部署位置

| 方案 | app.py 內嵌 | 獨立 Python Package（建議） | 獨立 Router Service |
|---|---|---|---|
| 相容性 | 需改 `app.py`（觸及 API contract 的既有 `skill` 參數） | 不動 `app.py` 之外介面；以函式庫被呼叫 | 需新服務、設定、部署 |
| 可測試性 | 差（與 Web 層耦合） | **好**（純函式＋資料檔） | 好（但需跨進程測試） |
| 回滾 | 需回滾 `app.py` | 刪除 package 即可回到「使用者手選」 | 需關服務 |
| 未來服務化 | 難 | **容易**（package 可直接包成 service） | 已完成但過早 |
| 風險 | 違反「不得改 app.py」 | 低 | 運維成本 |

**建議：獨立 Python Package**（如 `reach_router/`），`app.py` 只做一次性的 optional import（未來）、失敗即回退現有手選流程。此設計保留成長為 Service 的空間，且**本階段完全不需要** `app.py` 變更。

## 3. 全域 Router 與路由型 Skill 的職責邊界

```
使用者需求
   │
   ▼
[全域 Router] ── 1. 候選產生（規則：capability/intent tag；語意：補長尾）
   │              2. 硬限制過濾（generates_media=unknown → 需確認；
   │                 prohibited_actions 衝突 → 拒絕；
   │                 多候選互斥 → 要求裁決）
   │              3. 委派決策（委派給路由型 Skill 或直接回傳單一/串鏈）
   ▼
[路由型 Skill]（僅能在授權範圍內做子工作流規劃）
   │  - 不得跨出其類別邊界（例：short-drama 只能派 short-drama-*）
   │  - 不得自行呼叫媒體生成
   ▼
[原子／工作流型 Skill]
```

### 防護設計

| 風險 | 設計 |
|---|---|
| 循環委派 | **最大委派深度 3**；同一 Skill 在一次決策中不得被委派兩次（visited set） |
| 無限 rework | `rework` 邊不自動觸發；需使用者明確要求 |
| 權限 | 路由型 Skill 的 `delegates_to` 白名單＝同前綴家族（`short-drama-*`、`dongtai-man-*`） |
| 付費風險 | 依 `execution_gate`：`requires_confirmation`（`media_capability` 為 yes/partial、`side_effects.paid=present`）一律不回傳「已選定並執行」；`blocked_unverified`（`media_capability=unknown` 或 `side_effects.unknown=present` 或 `verification_status != verified`）不得執行 |
| 可追溯 | 每次決策輸出 `{input, candidates[], chosen, rejected[{slug, reason}], rule_hits[], depth, trace_id}`，與 SKL-04E 的 N3 精神一致（不得默默選） |
| 拒選 | 無候選時回傳 `no_match` 與原因清單；**禁止**強選（對應 SPEC 第 6 類） |

## 4. 決策紀錄格式（草案）

```json
{
  "trace_id": "rtr-20261206-0001",
  "input": "做一支達利夢境分鏡",
  "stage": "candidate_generation",
  "candidates": [{"skill_id": "surrealist-spatial-cinema", "score": 0.82, "basis": "atomic+media=no+tag:storyboard"}],
  "rejected": [{"skill_id": "surrealist-visual-intro", "reason": "prohibited_actions 與需求衝突：需要文字排版"}],
  "hard_blocks": [{"rule": "generates_media=unknown", "skill": "x", "action": "require_confirm"}],
  "delegation": null,
  "depth": 0,
  "verdict": "selected",
  "requires_user_confirm": true
}
```

## 5. 建議的實作切分（供核准時選項）

| 階段 | 內容 | 是否改 `app.py` |
|---|---|---|
| P1 | `reach_router/` package：規則層＋資料載入＋離線評測 harness | 否 |
| P2 | 前置 5 評測資料集（六類案例） | 否 |
| P3 | `app.py` 接入（optional，失敗回退手選） | **是**（需另行核准） |
| P4 | 語意層（本地 embedding 或遠端 API，需安全評估） | 否（package 內） |

## 6. 明確不做的事

- 不建 Service、不新增 runtime 依賴本階段
- 不改 `app.py`、MCP API、AI 導演、Workbench、Canvas
- 不把 154 個 `generates_media=unknown` 當成 `no`
- 不宣稱 Router 可直接上線
