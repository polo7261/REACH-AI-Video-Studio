# `image-prompts.md` 可複製輸出模板

此檔案由已接受規格生成。元資訊用於核對來源；只複製引用塊內的通用提示詞。不要手寫供應商引數。

**這份模板屬於結構化管線**（`image-prompt-specs.jsonl` 一路）。creator-first 專案的《圖片提示詞.md》骨架以 `SKILL.md` 為準：`## IMG-... · 中文名`，欄位寫成不加粗的
`- 參考：`（取「無外部參考」或完整 `REF-...` 語法），正文標題是 `### 可複製提示詞`。
不要把這裡的加粗欄位名、`參考圖用途`、`本次呈現` 或 `### 可複製通用提示詞` 搬進 creator-first 文件——
`creator_markdown_check.py` 按 `SKILL.md` 的骨架校驗，照本模板寫會被判「缺少參考欄位」。

```markdown
# EP<編號> · 資產圖片提示詞

> 來源：`image-prompt-specs.jsonl` 的已接受記錄
> 配方：`<recipe>@<version>`
> 範圍：本檔案僅提供提示詞，不觸發媒體服務；實際圖片生產交 `$short-drama-produce`

## `<display name>` · `<purpose>`

- **規格**：`IMG-<id>`
- **繫結**：`<asset-id>` + `<variant-id>`
- **用途**：<後續複用目標>
- **參考圖用途**：`<slot_id / order / reference>` 只決定 `<role / may_control>`；不得匯入 `<must_not_control>`；檢查狀態 `<observation ref | unverified + risks>`；無參考則寫“無”
- **文字來源政策**：`exact_readable | graphic_only | no_readable_text | pending_creator_text`
- **本次呈現**：`readable | symbolic | blank | postproduction`（附 source → treatment 對映）
- **注意**：<未阻斷的警告 / 創作者明確調整；無則寫“無”>

### 可複製通用提示詞

> <正文語言按 `short-drama.json#/format/prompt_language`（獨立執行時由使用者指定，未指定為 `en`）——這一格不預設中文。用途/主體與區分性錨點在前，狀態、構圖、空間/尺度、材質/光線、背景、文字政策、保持/排除依次展開。不要出現欄位名、hash、審查話術或生成歷史。>

### 變體/編輯說明

- **相對基準**：<基礎版本；非變體可省略>
- **變化**：<看得見的變化；無則省略>
- **必須保持**：<`preserve_set`；非區域性修改可簡寫或省略>
- **連續性影響**：<已接受的繫結 / 無；非區域性修改可省略>

---
```

每個資產或版本獨立一節；不要把多個互相沖突的造型、觀察方向或狀態合成一個可複製段落。
該檔案被手改過時，先按 `restore | adopt` 流程預覽將要恢復或採用的內容。
