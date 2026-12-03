# 設定圖出圖（場景 + 道具）· codex `$imagegen`

出圖走 codex 內建的 `$imagegen` 系統 skill，**不需要任何 API key**——用本機 codex 登入態。**沒有 codex 就整步跳過**，只交提示詞，其餘產出照常。

## 每個場景、每件道具各一張圖

### 場景

一張 16:9 橫構圖，主視角大圖 + **底部和右側的 L 形細節邊框**，細線分隔：

```
┌─────────────────────────────┬───────┐
│                             │ 細節 1 │
│      主視角（標準取景）        ├───────┤
│      場景的標準長相            │ 細節 2 │
│      ~72% 寬 × 70% 高        │       │
├─────────┬─────────┬─────────┼───────┤
│  細節 3  │  細節 4  │  細節 5  │       │
└─────────┴─────────┴─────────┴───────┘
```

- **主區（左上，約 72% 寬 × 70% 高）**：主視角 = 這個場景的標準取景 + 第一個光照狀態，這就是「這個場景長什麼樣」的唯一標準答案
- **右列 + 底行**：全部是**細節特寫**——一致性錨點和關鍵材質的近景，右列 2 格、底行 3 格左右
- 每個細節格都必須是主視角那個空間的裁切放大，**不許出現主視角里沒有的東西**——提示詞裡寫死 `nothing invented that is not present in the master view`

### 道具

同一套 L 形版面，差別三處：**純白背景**（每個面板都是，要摳圖）、主視角是主狀態的四分之三角度、底行放**其他狀態 + 側面正交視圖**。全圖**無人且無手**——拿著道具的手是最常見汙染，出現就重生成。尺度短語（handheld scale 等）必須在提示詞裡，否則皮箱會被畫成衣櫃。

提示詞欄位 `image.sheet`，場景和道具都落到 `./images/<slug>-sheet.png`（`slug` 命令生成安全檔名）。

## 三條硬要求

1. **全圖空景無人。**提示詞裡 `Absolutely no people anywhere` 必須在，反向提示詞禁人必須在。生成圖裡出現一個人影就重生成——環境資產裡的人洗不掉。
2. **一張圖裡只能有一個空間。**角色設定圖最容易出「一張圖兩個長相」，環境圖的對應崩法是**面板之間空間對不上**（左邊六排坐板、右上變成四排）。提示詞裡寫死 `THE SPACE MUST BE IDENTICAL ACROSS ALL PANELS`。拿到圖先核對錨點：每個錨點在主視角里找得到嗎？
3. **透視要穩。**環境圖最常見的廢圖是幾何融化、透視歪斜。反向提示詞裡 `warped perspective, melted geometry` 必須在（預設自帶）。

## 呼叫契約（與 novel-characters 相同）

- **跑在 codex 裡**：直接用 `$imagegen`，不要再 shell 出去調 `codex exec`
- **跑在 Claude Code**：shell 調本機 codex，**先探測版本最高的 binary**（舊版直接報錯），探測指令碼抄 `novel-characters/references/sheet.md` 的 `find_codex`
- 所有呼叫套 `env -u NODE_OPTIONS`（codex 繼承壞的 NODE_OPTIONS 會啟動即崩）
- **一個場景一次呼叫，絕不批次**（PNG 位元組會撐爆 rollout）
- 用了 `-i/--image` 這類變長引數時 **prompt 必須走 stdin**
- 提示詞裡明寫「copy to ./images/<slug>-sheet.png」，別讓圖留在 codex 預設目錄
- 單個失敗跳過不阻斷，最後彙總說明
- **不碰 CLI fallback**（要 `OPENAI_API_KEY`）

## 變體場景的出圖

`variantOf` 的場景**拿母場景的成圖當參考圖**（codex 的 `-i` 引數），提示詞 = 母場景主視角 + `changes` 的改動描述 + 一句 `keep the structure, materials and wear identical to the reference image`。這比從零生成一致得多——變體機制的意義就在這。

## 畫風一致性

同一部劇的所有場景應該像同一個美術組畫的。壓不住的話，拿第一個主場景的成圖當風格參考餵給後面的場景（同樣走 `-i` + stdin）。代價與角色 skill 相同：第一張定基調，出得不好就得重來。
