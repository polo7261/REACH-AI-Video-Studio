# 圖片提示詞階段契約

本階段只擁有 `劇集/<EP>/圖片提示詞.md` 中的 `IMG-...` 項：用途、參考邊界和可複製正文。它繼承
視覺設定與專案視覺方向，不改寫資產身份、地理、劇情狀態或鏡頭邊界。

每項參考都寫清可以控制什麼、不能控制什麼；沒有獲授權的畫素觀察時保持未知。區域性修改直接寫目標、
變化、保持項和連續性影響，不建立 prompt spec、QA 或接受記錄。

## 本階段規則

### `IMG`

| ID | Class | Knowledge |
|---|---|---|
| IMG-01 | structural_invariant | Each `IMG-...` item names the exact visual-setting item and current variant it depicts. |
| IMG-02 | craft_default | Put distinguishing identity, geometry, scale, or state before generic quality language. |
| IMG-03 | reviewed_invariant | Character sheets preserve identity while depicting one coherent Look. |
| IMG-04 | reviewed_invariant | Location plates preserve geography, orientation, anchors, material, and light, normally without cast. |
| IMG-05 | reviewed_invariant | Prop plates preserve scale, shape, material, wear, function, and text policy. |
| IMG-06 | structural_invariant | Edit prompts declare exact target, changes, preserve set, and expected continuity impact. |
| IMG-07 | structural_invariant | Readable text cannot coexist with a global no-text constraint. |
| IMG-08 | reviewed_invariant | A claim about reference pixels requires a creator/reference-owner description or authorized input-reference observation bound to the inspected bytes; otherwise admission stays unresolved, and a negative prompt cannot stand in for evidence. |
| IMG-09 | reviewed_invariant | Each reference states its purpose, what may be copied, and what must not be copied; a composition-, scale-, or effect-only reference cannot redefine identity, content, text, or story state. |
| IMG-10 | reviewed_invariant | Views of one Location in the same time/weather state share key-light source, colour-temperature relation, and contrast direction; any difference cites a recorded cause and its delta. |
| IMG-11 | reviewed_invariant | A lookdev frame binds accepted visual direction and production profile across a declared character-expression, core-location, or high-pressure test axis; a high-pressure frame also binds exact screenplay blocks for story state and information permission, while style references may control only declared surface treatment and never identity, fixed geography, story state, cast count, or prop text. |
| IMG-12 | reviewed_invariant | Each real input reference has a stable `REF-...` slot binding explicit order, a visible project-relative path or other unambiguous artifact locator, a Chinese label, and may-control/must-not-control scope. Reordering preserves slot identity; replacing media explicitly revises that slot's locator. `IMG-...` remains reserved for image-prompt headings. |
| IMG-13 | structural_invariant | An `IMG-...` item named by a continuity lock in `視覺設定.md` carries that lock's surface verbatim in its copyable prompt. |
| IMG-14 | structural_invariant | Every `REF-...` slot an image-prompt item declares carries one 用途 from the closed set 身份/造型狀態/地理/構圖/尺度/效果/起始幀/結束幀/風格, the same vocabulary the storyboard uses, so one picture answers one question. An asset board normally uses the first six; 起始幀 and 結束幀 belong to a shot. |

規則分級由高到低：`structural_invariant`（結構缺陷，阻斷）、
`reviewed_invariant`（需證據判斷）、`craft_default`（常用做法，可覆蓋）、
`taste_option`（創作者選擇，不作缺陷）。創作者已接受的事實優先於本表。
