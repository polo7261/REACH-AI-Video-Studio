# MiniMax H3 提示詞方言

只在目標檔案明確寫 `target_video_model: minimax-h3` 時使用。推薦檔案：

```json
{
  "target_video_model": "minimax-h3",
  "video_prompt_dialect": "minimax-h3",
  "video_prompt_language": "en",
  "native_duration_seconds": {"min": 4, "max": 15},
  "supported_generation_modes": ["text", "first_frame", "first_last_frame", "reference"],
  "audio_generation": "same_pass"
}
```

H3 的結構欄位用英文；這不等於把中文對白翻成英文。每句中文對白保持原文並寫成
`<d>[Chinese] 逐字臺詞</d>`，由穩定說話人 ID 引出。不要在對白前增加外語、語氣詞或未寫入劇本的開場句。

點名 MiniMax H3 只選定模型與方言，不表示創作者選了文生影片。當鏡頭需要人物、場景、道具或起始構圖一致性時，
先按主 Skill 完成真實圖片發現與缺口列表。有任何必要圖片仍缺失時，不因 H3 同時支援 Base 模式就默默改用文生影片。

## Base / 首幀 / 首尾幀

文生影片、首幀和首尾幀使用三段結構：

```text
integrated_multimodal_description: [Shot 1] ...
overall_soundscape: ...
non_diegetic_music: ...
```

- `integrated_multimodal_description` 按 `[Shot 1]`、`[Shot 2]` 寫畫面、動作、說話人、逐字對白和同步聲音；
  單鏡也保留 `[Shot 1]`。第一鏡不加切鏡時間戳，後續切鏡用 `[Shot 2] At 00:03.500, ...`，時間遞增且落在本次生成時長內。
  小樣本觀察到切點接近要求，但仍有偏差；交付要求精確時應檢查實際切點並在剪輯中調整。
- `overall_soundscape` 彙總環境聲、物理音效和非語言人聲，不重複對白；對白事件留在上面的主時間線。
  無非畫內配樂時寫 `non_diegetic_music: N/A`，不要留空讓模型補樂——這一條有實測支撐，見
  [無對白鏡](#無對白鏡)。
- 首幀模式從輸入幀的可見姿態開始；首尾幀模式只能到達上游已接受終點，不發明過渡後的新狀態。

## 無對白鏡

在 `overall_soundscape` 寫清全鏡的環境聲、音效或靜默。
**`craft_default`**：優先描述需要的聲軌；必要時可以補「無對白」，不因用了否定句判錯。
人物嘴部狀態按實際表演寫，不能把無對白一律改成全程閉嘴。

無非畫內配樂時保留 `non_diegetic_music: N/A`。小樣本中省略這一層出現過額外配樂，
顯式寫空可作為 H3 的預設寫法，不保證所有生成都遵守。
時間線總結只列本鏡實際存在的聲音層，不照抄包含對白的模板。

## 選哪一種模式

模式由本鏡「輸入參考圖」裡各槽位的 `用途` 決定，不由“想不想用多模態”決定：

| 本鏡繫結的圖 | H3 模式 | 正文結構 |
|---|---|---|
| 沒有圖，且創作者已明確選擇文生影片 | Base（文生） | 三段 |
| 只有一張 `用途：起始幀` | `first_frame` | 三段 |
| 一張 `用途：起始幀` + 一張 `用途：結束幀` | `first_last_frame` | 三段 |
| 其他任何組合（起始幀與人物/地點/道具圖同時存在，或只有人物/地點/道具圖） | `reference`（full-reference） | 六段 |

`REF-...` 和 `PLAN-...` 在這張表裡同權：模式由 `用途` 組合決定，與圖片此刻在不在專案裡無關。
創作者在 H3 的網頁介面裡自己掛圖時，正文照這張表寫，`順序` 就是他掛圖的次序。

H3 官方另有隻給尾幀、由模型推斷開場的 L2VA 模式。本套件不使用它：開場由分鏡已接受的起點決定，
把它交給模型推斷會讓 `SHOT-...` 的起點失去權威。因此 `結束幀` 只在同時繫結 `起始幀` 時出現。

第四行是最常見、也最容易寫錯的一種。H3 的首/尾幀輸入與參考輸入**互斥**，所以「起始幀 + 角色板 +
場景板」不能拆成 `first_frame` 加 `reference_image`：整組統一走 full-reference，起始幀也以
`reference_image` 送入，正文按下面的標籤編號引用。用哪一種模式在《影片提示詞.md》裡由 `用途` 組合讀出，
不寫進「生成方式」欄位——該欄位仍只有「文生影片」和「圖生影片」兩個值。

## Full-reference

任何 `reference_image`、`reference_video` 或 `reference_audio` 進入任務時，改用六段結構，段名和正文說明均用英文：

```text
subject_definitions: ...
summary: ...
retention_analysis: ...
detailed_description: [Shot 1] ...
overall_soundscape: ...
non_diegetic_music: ...
```

**這六段是一條提示詞，一次整體提交。** 它們是同一個 `MOTION-...` 的可複製正文，從第一段到最後一段
一起放進那一次生成的提示詞框，不是六次生成、也不是隻提交第一段。三段結構的 Base / 首幀 / 首尾幀同理。
一鏡一次生成，所以下一鏡換成它自己那條完整正文。

### 素材標籤怎麼編號

正文用 `<Picture N>`、`<Video N>`、`<Audio N>` 指向本次 job 的實際素材，`<Subject N>` 指向可複用的可見內容。
**編號按同類素材在本鏡「輸入參考圖」裡的 `順序` 遞增**：第 1 張圖片是 `<Picture 1>`，第 2 張是 `<Picture 2>`，
影片和音訊各自從 1 開始。生產端 compiler 按同一順序附加引用契約，所以文件裡手寫的編號必須和 `順序` 一致；
兩套編號不一致時模型會收到互相矛盾的素材說明，而介面不會報錯。

因此寫 full-reference 正文前，先把本鏡的槽位按 `順序` 列一遍，例如：

```text
REF-SHOT-START（順序：1；用途：起始幀）  -> <Picture 1>
REF-XIAOYU-SHEET（順序：2；用途：身份）  -> <Picture 2>
REF-STUDY-PLATE（順序：3；用途：地理）    -> <Picture 3>
```

這份清單不依賴檔案路徑，只依賴 `順序` 和 `用途`，所以圖片由創作者自己掛載時它照樣成立：
把上面的 `REF-` 換成 `PLAN-`，定位符換成 `SHOT-...` 或 `IMG-...`，正文一個字都不用改。
創作者按 `順序` 在生成介面裡掛圖，`<Picture N>` 就對得上。

`PLAN-...` 的圖套件沒有看過，所以 `subject_definitions` 和 `retention_analysis` 寫的是
**這張圖按它的 `用途` 必須保留什麼**，事實取自《視覺設定.md》和本鏡凍結關鍵幀，而不是對畫素的觀察結論。
兩種槽位的句式相同：`用途` 決定保留什麼，本來就不是看圖看出來的。不要因為圖沒進專案就改寫成
「未驗證」或省略保留強度——那會讓執行端收不到本鏡真正的保留要求。

`subject_definitions` 把每個主體綁到它的標籤上，句式為
`<Subject 1> is the ... in <Picture 2>, with ...`；`retention_analysis` 逐條寫保留強度和出現的鏡次，
視覺素材用 `fully_preserved`、`partially_preserved`、`attribute_transfer`、`weak_reference`，
音訊素材用 `fully_copy`、`partially_copy`、`reference`、`weak_reference`，例如
`<Subject 1> (appears in [Shot 1]): fully_preserved - 短髮輪廓、連帽外套配色與鞋型保留`。
每個標籤在六段裡保持同一寫法，不留下沒有定義的標籤。

### 每張圖帶什麼、不帶什麼

`用途` 決定這一張在正文裡被要求保留什麼，具體到哪幾項由該槽位自己寫下的 `控制` 範圍決定。

需要保留構圖時，在 `控制` 中點名構圖、站位或機位高度。
`不得控制` 記錄不應照搬的內容，生成後仍需檢查實際參考影響，不能把文字宣告當成模型保證。

`起始幀` 只錨定開場構圖與姿態，`身份` 錨定這個人跨鏡不變的長相與體態（角色板同時固定本集造型時，
`控制` 裡會寫明），
`地理` 只錨定空間關係，`造型狀態` 只錨定服裝與損汙。把這條差異寫進 `retention_analysis`，
不要讓角色板順帶決定構圖，也不要讓場景板順帶決定人物長相。

角色始終使用同一個說話人 ID；中文對白只出現在 `<d>[Chinese] ...</d>` 內。禁字幕寫進可見文字約束，
與獲准的畫內文字分開。
Full-reference 的逐字對白與同步聲音放在 `detailed_description` 的對應事件裡，`overall_soundscape` 仍只彙總底聲與音效。
不要為了“多模態”把所有資產圖都帶上；每鏡只繫結它真正可見且需要保持的起始幀、人物、地點或關鍵道具圖。

### 一個完整例子

分鏡裡的槽位（三張圖：本鏡起始幀、角色板、場景板）：

```markdown
- 輸入參考圖：REF-SHOT002-START（順序：1）· 劇集/EP001/製作成果/images/SHOT-EP001-002.png《SHOT-EP001-002 起始幀》（用途：起始幀；控制：起始構圖、雙人站位；不得控制：尚未發生的動作、終態）；REF-XIAOYU-SHEET（順序：2）· 輸入/參考圖/小雨定妝.png《小雨定妝照》（用途：身份；控制：臉型、髮型剪影、身高比例；不得控制：構圖、動作、表情）；REF-STUDY-PLATE（順序：3）· 輸入/參考圖/家庭書房.png《家庭書房場景圖》（用途：地理；控制：書桌方位、書架牆、燈位；不得控制：人物身份、動作、道具狀態）
```

對應的 full-reference 正文（`生成方式：圖生影片`，模式為 `reference`）：

```text
subject_definitions: <Subject 1> is the elementary-school boy in <Picture 2>, with a round short black haircut and a light grey-blue hooded jacket over a white inner shirt. <Subject 2> is the home study in <Picture 3>, with the desk against the window wall, a full bookshelf on the left and a warm desk lamp. <Picture 1> is the opening composition of this shot.
summary: The boy leans over an open textbook at his desk and stops when he notices the printed map.
retention_analysis: <Picture 1> (appears in [Shot 1]): fully_preserved - overhead framing, desk edge position and the boy's seated placement open the shot exactly as supplied. <Subject 1> (appears in [Shot 1]): fully_preserved - face shape, hair silhouette and the jacket-over-shirt layering stay identical; his pose and expression are set by this shot, not by <Picture 2>. <Subject 2> (appears in [Shot 1]): partially_preserved - desk orientation, bookshelf wall and lamp position are kept; the props on the desk follow this shot.
detailed_description: [Shot 1] ...
overall_soundscape: ...
non_diegetic_music: N/A
```

三張圖各自只負責一件事：`<Picture 1>` 給構圖，`<Picture 2>` 給身份，`<Picture 3>` 給地理。
把這條差異寫進 `retention_analysis`，生成後檢查身份、構圖與地理是否分別保留。

## 素材數量上限

一次生成最多 1 張首幀、1 張尾幀、9 張 `reference_image`、3 段 `reference_video`、3 段 `reference_audio`；
影片與音訊每段 2–15 秒，且各自合計不超過 15 秒。解析度取 `768P` 或 `2K`（`MiniMax-H3-Max` 另為 `480P`/`768P`）。
超過上限時在分鏡階段按重要性取捨，並寫明放棄了哪些參考，不在正文裡假裝它們仍然生效。

本鏡還沒有起始幀圖片時有兩條路：由 `$short-drama-produce` 從 `分鏡.md` 的 `SHOT-...` 凍結關鍵幀生成，
拿到真實檔案後由分鏡 owner 綁成 `用途：起始幀` 的 `REF-...`；或者由創作者把該鏡的凍結關鍵幀正文複製到
自己的工具裡出圖，本輪先記成 `PLAN-...（用途：起始幀）`、定位符寫本鏡 `SHOT-...`。
兩種寫法本階段都原樣抄入，正文寫法相同。

`輸入參考圖` 只登記參考**圖片**。連續段需要的上一段實際影片與實際音訊不走這個欄位，由下面的
「連續段」小節和生產 job 的繫結承擔；不要為了湊成一份清單把影片路徑塞進 `REF-...`。

## 連續段

H3 的首/尾幀模式與 full-reference 模式互斥，不能在同一請求混用 `first_frame`/`last_frame` 和
`reference_image`/`reference_video`/`reference_audio`。連續段需要上一段實際影片和實際尾幀時，統一走
full-reference：

- 上一段實際影片：`reference_video`，正文稱 `<Video 1>`，控制動作、節奏和聲音連續；
- 該影片的實際尾幀：`reference_image`，正文稱 `<Picture 1>`，只作為新段開場的可見姿態與構圖錨點。

不要把尾幀標成 `first_frame`。這不是措辭偏好，而是 H3 官方介面的互斥輸入契約。

## 時長

**`structural_invariant`（執行端契約）**：MiniMax-H3 的 `duration` 必填，為 4–15 的任一整數秒，
並非只有 5/10/15 三檔。網頁介面或 job 的時長設定要與分鏡時長和正文終點一致；寫在提示詞裡的秒數
不能替代生成設定。短動作在合法鏡長內完成並保持已接受終點；超過 15 秒的鏡頭回分鏡按閉合狀態拆開。
本階段不偷改鏡頭秒數。

`MiniMax-H3-Max` 是另一型號：5–15 秒、480P/768P，僅支援文生和首/尾幀，不支援 full-reference。
不能把本頁 H3 的參考音訊路徑或 4 秒下限套到 Max。

### 對白容量與自然語速

**`craft_default`**：按 [對白預算](performance-action-timing.md#對白預算) 先核對完整發聲需要多久，
再給主時間線安排開口、停頓與落點。分鏡鏡長夠長但開口太晚，一樣會趕詞。
H3 中文小樣本可參考約 4.1 個可發聲字/秒；用實際可發聲區間估算，生成後核對臺詞完整性。
樣本出現過趕詞與靜默截斷，不能據此確定通用截斷閾值。
口語語言、聲線與語速描述放在 `<d>` 外；`<d>` 內只放語言標籤和逐字臺詞，不放秒數或表演指令。
穩定說話人用 `(S1)`、`(S2)`；full-reference 中說話人物同時寫 `<Subject N> (Sx)`。

無參考音訊時，以自然語言交代說話方式、開口 cue、句間停頓和說完後的動作；文字估時區間只留在鏡頭說明中，
不把每個詞硬塞進小數秒槽。實際有音訊對齊依據或已接受的精確時點時，才據此細化聲音時序。
H3 官方介面未提供獨立 `speech_rate` 引數，也沒有公佈「中文每秒固定幾字」的可靠公式；
提示詞中的語速與時機是生成指導，不能當作秒級執行保證。僅追加“自然語速”無法補上缺失的發聲時間。

同一次生成內，已接受的對白跨切鏡時可以用 `<scenetrans>` 並宣告聲音連續；它不會增加總時長，也不能
保證兩個獨立 job 的音訊無縫銜接。`<cutoff>` 表示影片結束時有意截斷髮聲，只用於劇本已要求的截斷，
不用於處理裝不下的完整臺詞。

### 有配音或參考音訊時

**`craft_default`**：已有同句同表演音訊時，先測實際發聲與停頓，再確定鏡長。沒有現成音訊仍可按文字估計
寫提示詞，不為完成本階段自動呼叫 TTS 或生成服務。

- 只參照音色、情緒或說話方式：使用 `reference`；它會重新表演本鏡臺詞，不能拿參考音訊的檔案長度
  當作新臺詞時長，也不攜帶參考音訊裡無關的原話。
- 已接受完整聲音軌原樣複用：`fully_copy` 表示整條最終音軌；只用對白層或片段並另加環境聲時使用
  `partially_copy`，寫清源片段與目標時間的對應。複用用到的發聲區間要完整容納，不為適配鏡長壓縮語速。
- 參考音訊走 full-reference，配合至少一張參考圖或一段參考影片；每段音訊 2–15 秒，最多三段、合計
  不超過 15 秒。圖片改用 `reference_image`，不能與 `first_frame`/`last_frame` 混用。

`fully_copy` 等是官方提示詞的複用意圖，不是逐樣本一致的驗收證明。生成後核聽逐字內容、語速、停頓、
尾音完整性與口型；專案需要精確鎖定已有音軌時，以後期保留該音軌並核對畫面同步作為最終依據。

### Context-IR 的作用

H3-Context-IR 把多模態輸入增強成結構化提示詞，本身不生成影片，且仍要求呼叫方先給出 4–15 秒的
`duration`。它不能代替對白預算。若執行端使用該服務，檢查增強後的逐字臺詞、聲音時間線與原時長一致，
不因使用官方增強就跳過容量檢查。

官方依據（2026-09-07 核對）：

- [Base 提示詞指南](https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/references/base-en.txt)：對白位置、說話人、語速描述、切鏡時間戳與跨鏡發聲。
- [Full-reference 指南](https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/references/ref-en.txt)：六段結構、音訊引用與複用語義。
- [影片生成 API](https://platform.minimax.io/docs/api-reference/video-generation-v2-create)：必填時長、型號差異和輸入模式互斥。
- [官方 CLI 的 H3 指南](https://github.com/MiniMax-AI/cli/blob/main/skill/h3-video/references/h3-video.md)：音訊配合視覺參考，聲音對齊與生成後檢查。
- [Context-IR API](https://platform.minimax.io/docs/api-reference/video-generation-v2-h3-context-ir)：提示詞增強和獨立的時長輸入。
