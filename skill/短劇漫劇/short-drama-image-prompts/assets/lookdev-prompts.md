# `lookdev-prompts.md` 可複製輸出模板

此檔案由已接受 Look Development 規格派生。它展示視覺方向怎樣跨測試軸保持，
只複製引用塊內的自然語言提示詞；本檔案不觸發圖片或媒體服務，實際生產交
`$short-drama-produce` 並單獨確認。

**這是專案級檔案，不是某一集的創作文件。** 它不參與 `creator_markdown_check.py` 的
五文件校驗；某一集要用的資產提示詞寫進該集的《圖片提示詞.md》，骨架以 `SKILL.md` 為準。

```markdown
# 專案 Look Development 提示詞

> 來源：`lookdev-image-prompt-specs.jsonl` 的已接受記錄
> 視覺方向：`short-drama.json#/creator_authority/visual_direction/choices/look_development`
> 範圍：僅代表幀提示詞，不擁有角色身份、地點地理或劇情狀態

## `LOOKDEV-<id>` · `<人物表現 | 核心地點 | 高壓力場景>`

- **測試問題**：<本幀要暴露的視覺方向風險>
- **繫結事實**：<準確身份/變體；高壓力幀再列 scene/block refs>
- **跨軸穩定**：<形狀、材質、色彩、陰影、景深或密度中的共同規則>
- **本幀可變**：<當前場景允許變化的部分>
- **風格參考許可權**：`<slot_id / order / reference>` 只決定 `<may_control>`，不得匯入 `<must_not_control>`
- **仍未知**：<只能由授權生產觀察回答的風險；無則寫“無”>

### 可複製通用提示詞

> <只寫可被畫出的主體、空間、構圖、材質、光色和狀態；不含欄位名、hash、審查話術、供應商引數或生成歷史。>

---
```

三類測試幀不要求固定數量或宮格。人物/地點幀沒有劇情職責時不列 scene/block refs；高壓力幀必須
顯示其準確來源。規格或視覺方向改了就重新派生本檔案，不直接手改快取。
