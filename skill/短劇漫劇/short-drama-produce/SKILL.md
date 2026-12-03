---
name: short-drama-produce
description: 在創作者明確確認後，執行短劇專案的圖片、影片、TTS/配音或時間線音樂生產任務，並把結果與精簡執行記錄落回專案。使用者說“生成這張圖/這段影片/這句配音/這段配樂”“開始跑圖/跑影片/合成語音/生成音樂”“把已確認提示詞送去生產”，或要求批次執行已確認媒體任務時使用；不負責創作提示詞、鏡頭、臺詞、歌詞或聲音身份，也絕不把預覽、繼續、預算說明或既有接受狀態當作本次付費生產確認。
license: MIT
---

# 確認後生產

本技能只負責把已經寫好的生產規格安全送到執行環境配置的 adapter。圖片提示詞仍歸
`$short-drama-image-prompts`，影片提示詞歸 `$short-drama-video-prompts`，臺詞與錄音表歸
`$short-drama-write`，聲音身份歸 `$short-drama-assets`。

## Quick Start

只在使用者明確要求實際生成後，從當前 `圖片提示詞.md`、`分鏡.md` 或 `影片提示詞.md` 中
取出本次提示詞，建立一個有邊界的執行 job。creator-first job 的 `source` 必須指向擁有這條提示詞的
當前 Markdown，`source_entry` 必須點名該文件允許的二級標題：`圖片提示詞.md` 用 `IMG-*`，
`影片提示詞.md` 用 `MOTION-*`，`分鏡.md` 用 `SHOT-*`（modality 為 `image`，正文取該鏡的
`### 凍結關鍵幀提示詞`）。此選擇器只提取首幀；尾幀需先由圖片提示詞階段建立獨立 `IMG-*` 狀態圖條目，
再從 `圖片提示詞.md` 準備 image job。創作者也可以提供已有起始幀——
在自己的工具裡出圖再放進專案同樣成立，圖片始終不進專案時走分鏡的 `PLAN-...`；
產出落在 `劇集/<EP>/製作成果/images/` 後，分鏡 owner 才能把它綁成 `用途：起始幀` 的 `REF-...`。存在真實參考圖時，
還必須逐張填寫 `reference_bindings` 的槽位、順序、路徑、中文名、用途以及允許/禁止控制範圍；
內建影片 adapter 把這裡的 `用途` 欄位讀成供應商自己的 role，只接受它公佈的取值
（MiniMax 為 `first_frame`/`last_frame`/`reference_image`/`reference_video`/`reference_audio`，
Seedance 為三個 `reference_*`）；帶參考圖卻沒有繫結的 job 會直接失敗，不替它猜一個 role。
本地圖片由內建 adapter 按 base64 data URI 直接送出，不需要自建上傳服務。
條目的「輸入參考圖」寫成 `PLAN-...` 時，那些圖片在創作者自己的工具裡，專案內沒有檔案可送：
`prepare` 直接失敗並說明先把真實檔案放進專案、改寫成 `REF-...`，不拿計劃當輸入，也不靜默丟掉參考。
`references` 可以省略並由繫結順序生成，也可以作為相同順序的顯式映象。輸出放在
`劇集/<EP>/製作成果/`；這個 job 是生產工具的臨時輸入，不是第六份創作文件：

```bash
python3 {技能目錄}/scripts/production_tool.py prepare <project> --job <臨時-job.json>
```

先展示 `prepare` 的完整預覽；此時不會呼叫供應商。

## 硬閘門

每次生產都必須經過以下四步，順序不可合併：

1. 建立一個有邊界的 job：一種 modality、明確數量、完整 prompt/spec、參考檔案、引數、輸出路徑和 adapter profile。
2. 執行 `prepare`，把返回的完整預覽展示給創作者，尤其是數量、prompt、source entry、
   reference bindings、references、outputs、overwrite 與 adapter。creator-first job 會在這一步機械核對
   所選標題裡的可複製提示詞，以及參考圖槽位、順序、路徑、中文名和控制邊界；任一漂移都 fail closed。
3. 等創作者在**看到這份預覽之後**明確確認。只有明確同意這項當前任務，才執行 `confirm`；
   “繼續”“都做完”“預算沒問題”、上游內容已接受或之前確認過另一版，都不算本次生產確認。
4. 執行 `run`。它會在啟動 adapter 前消費一次確認；成功或失敗後再次執行都必須重新確認，
   防止失敗重試意外產生第二筆費用。

job、prompt、引數、輸出路徑或直接輸入任一變化，舊確認立即失效。不得代替創作者填寫確認。
當前已確認 job 是本輪唯一工作單元；執行結束後回報結果並交還控制權，不自動準備下一批或啟動審查。

`分鏡.md` 的「輸入參考圖」路徑只是創作階段的可讀依據與使用意圖，不是生產輸入快照。進入生產時，
creator-first job 必須從 `圖片提示詞.md` 或 `影片提示詞.md` 的對應條目建立繫結；`prepare` 展示的
`reference_bindings`、`references` 與已確認 job 才是本次 adapter 實際讀取哪些檔案位元組、各自允許
影響什麼的權威。非 creator 的結構化規格可不填 `source_entry`/`reference_bindings`，繼續只使用顯式
`references`；但新的 image/video job 只要 `source` 指向 canonical `圖片提示詞.md` 或
`影片提示詞.md` 就強制使用對應 selector，不能靠省略欄位降級繞過。升級前已經 prepare 並落盤的
舊 job 仍可按原指紋讀取。
新生產結果不自動回填或重新整理分鏡；需要把它改為後續輸入時，由分鏡 owner 修訂文件，再建立新 job
並重新預覽、確認。

## 命令

只在進入生產邊界後把當前提示詞和執行引數寫成臨時 JSON；影片與圖片 job 的
`parameters.prompt_language` 跟隨當前可複製正文已經解析出的提示詞語言，使 adapter 追加的參考約束
使用同一種語言，而不是重新回退成固定英文。不要在創作階段為每條提示詞預建 job。
格式和 adapter 契約見
[adapter-contract.md](references/adapter-contract.md)。命令由
[production_tool.py](scripts/production_tool.py) 提供，然後執行：

```text
python3 <本技能目錄>/scripts/production_tool.py prepare <project> --job <job.json>
python3 <本技能目錄>/scripts/production_tool.py confirm <project> --job-id <id> --confirmation "CONFIRM <id> <code>"
python3 <本技能目錄>/scripts/production_tool.py run <project> --job-id <id> --adapter-config <outside-project-config.json>
python3 <本技能目錄>/scripts/production_tool.py status <project> --job-id <id>
python3 <本技能目錄>/scripts/production_tool.py collect <project> --job-id <id> --adapter-config <outside-project-config.json>
python3 <本技能目錄>/scripts/production_tool.py audit <project>
```

`prepare` 只驗證並預覽，不生產。`confirm` 只儲存與當前 job 指紋繫結的一次性確認。
`run` 才啟動 adapter。`collect` 只取回**已經提交過、已經計費**的那次任務的結果，
不重新提交、也不需要新的確認——見下面「中斷不等於要重跑」。`audit` 只對賬本地任務歷史、失敗後恢復、重複內容嘗試和當前輸出位元組，
不會呼叫供應商，也不把技術成功、檔案存在或雜湊一致寫成媒體品質結論。同一 job 存在未決
`running` attempt 時禁止重新 prepare、confirm 或 run；先等待完成或排查遺留 attempt。

## 輸入選擇

- **image**：讀取 `圖片提示詞.md` 的當前 `IMG-*` 可複製正文，或 `分鏡.md` 的當前 `SHOT-*`
  凍結關鍵幀正文，加上必要參考圖和明確的輸出尺寸/數量；creator-first job 使用 `source_entry`
  鎖定這一條。資產板走 `IMG-*`，某一鏡的起始畫面走 `SHOT-*`；兩者不互相替代。
- **video**：讀取 `影片提示詞.md` 的當前 `MOTION-*` 可複製正文，並核對 `分鏡.md` 中對應鏡頭、
  凍結關鍵幀、時長與畫幅；creator-first job 使用 `source_entry` 鎖定這一條。連續段選擇從上一段
  生成結果續接時，下一段 job 同時繫結上一段實際影片和從該影片取得的實際尾幀，並保留
  `continuity_video`、`actual_tail_frame` 的不同職責；供應商 role 由目標模型 adapter 翻譯。H3 的這組
  輸入統一譯為 `reference_video + reference_image`，不能混成 `reference_video + first_frame`；不以
  計劃尾幀或文字描述代替真實檔案。
- **tts**：從 `劇本.md` 讀取原句與表演要求，聲音參考由使用者或現有媒體明確提供。不得在生產 job
  中改詞，也不為 TTS 新建第六份創作文件。
- **music**：讀取 `影片提示詞.md` 中創作者已確認的時間線音樂章節；主題曲使用已確認歌詞，純配樂
  不攜帶歌詞。供應商不能精確承諾時長時，生成源音軌後仍由 `$short-drama-edit` 按文件裡的混音意圖完成落點、
  迴圈、淡入淡出和對白 ducking。

一個 job 不混合 modality。大批次工作拆成創作者能看清數量和成本邊界的小 job；不為方便把整季
隱式塞進一次確認。

## Adapter 邊界

adapter 配置必須在專案外，只包含 argv 命令和超時；憑據由 adapter 自己從程序環境或系統憑據
儲存讀取。專案 job、確認記錄、執行記錄和 Dashboard 都不得儲存金鑰。

指令碼以 JSON stdin 呼叫 argv 陣列，不使用 shell，不拼接命令。adapter 返回本地臨時檔案；工具只
接受與已確認 targets 完全一致的結果，並把完整檔案原子複製到專案的 `劇集/<EP>/製作成果/`
目錄。專案和上游 Skill 不寫死供應商、模型或即將變化的 API。

內建圖片/影片 compiler 會根據已確認的 `reference_bindings`，按順序向供應商 prompt 附加一段確定性的
引用語義說明（中文名、用途、允許控制與不得控制範圍）；不會把槽位名誤當成要渲染進畫面的文字。
外部 adapter 也必須保留這組語義或明確拒絕，不能只上傳檔案而靜默丟失控制邊界。

本技能可選提供四個 stdlib adapter，均透過專案外 adapter config 選擇，憑據只從執行環境讀取：

- [Seedance](references/providers/seedance.md)：模型/Endpoint ID 必須由賬號顯式配置；compiler 支援
  官方圖片、影片和音訊參考 role，內建 runtime 未配置可信上傳時仍拒絕本地參考檔案。
- [GPT Image 2](references/providers/gpt-image-2.md)：無參考圖走 generation，有參考圖走 edit；
  固定高保真引用並校驗尺寸、格式與透明背景限制。
- [MiniMax Music](references/providers/minimax-music.md)：使用 `music-3.0` 與 hex 結果，區分主題曲
  和純配樂，不偽造時長請求欄位。
- [MiniMax 語音](references/providers/minimax-speech.md)：`tts` 模態；模型與 `voice_id` 都必須
  由賬號與文件顯式給出，不內建音色清單。只從預置音色合成，不做聲音克隆——克隆是授權問題，
  創作者授權的參考錄音按普通創作者輸入走 `輸入/`。
- [MiniMax H3 影片](references/providers/minimax-h3-video.md)：模型 ID、解析度集合與時長區間必須
  由賬號顯式配置；提示詞進 `content` 的 text 項，參考圖按顯式 role 繫結，本地參考在沒有可信上傳時
  fail closed。該模型與畫面同一次生成聲音，寫法影響見影片提示詞技能的目標模型能力檔案。

這些 adapter 是已驗證請求契約，不是賬號可用性或生成品質保證；正式生產仍必須透過上面的本次
確認閘門，並由審查 Skill 判斷產物品質。

倉庫自帶 `fixture_adapter.py` 只用於離線測試，不代表真實生成品質或預設生產 adapter。

## 中斷不等於要重跑

影片任務在**提交那一刻**就已經計費，不是在拿到結果時。提交之後的一切——輪詢幾分鐘、下載——
都可能被程序被殺、斷網、機器休眠打斷。內建 adapter 因此在拿到供應商任務 ID 的第一時間就把它
寫進 `handle_path`（早於第一次輪詢），這個路徑不隨本次嘗試一起刪除。

於是中斷之後有三條確定的動作，不必再花一次錢：

1. `audit` 會把帶著任務 ID 的未完成嘗試報成 `orphaned_provider_job`，
   `action` 是 `collect_before_retry`；
2. `collect` 用那個 ID 取回結果並把這次嘗試標成成功；
3. 只有在 `collect` 也確認那邊確實失敗之後，才走重新確認與重投的老路。

**不要在 `audit` 報出 `orphaned_provider_job` 時直接重投**——那是在為同一個鏡頭付第二次錢。
`collect` 不走確認閘門是有意的：閘門防的是意外花錢，而 collect 不花錢；
如果它也要求重新確認，那麼中斷之後最省事的路徑就變成再付一次，正好是閘門要防的事。

## 結果與複核

成功後回報實際輸出路徑、媒體型別和執行狀態；不要把“adapter 返回成功”寫成品質結論。
多工或重試後先執行 `audit`：終態失敗按 `retryable` 路由，重試仍須新的明確確認；輸出缺失或
檔案的雜湊或大小不再等於執行記錄時，先複核當前位元組或重新生產。`repeated_content` 只是成本與診斷訊號，
不能自動判定同文重試合理或不合理；`running_attempt` 是未決運營狀態，audit 必須返回 attention。
失敗按三路走。超時、限流、服務端錯誤這類技術失敗可做有上限重試。失敗資訊點名了被拒的是哪
一項輸入——提示詞文字、參考圖或音訊——就先改那一項再投：文字被拒改寫那一句，把「一拳砸在
對方臉上，血順著下巴滴」換成「一拳揮空，對方側身避開，桌上的杯子被帶倒」；參考圖被拒換一張
構圖與角色一致、畫面本身合規的圖；音訊被拒重錄那句臺詞。改動寫進新的 job 重新 prepare，讓創
作者在預覽裡看到改的是哪一項再確認；原樣重投的那次確認不產生修復，只產生一筆費用。重複內容
缺陷回到對應 prompt/spec owner。
生產結束後不自動進入剪輯。素材要裝配成成片時由使用者點名 `$short-drama-edit`；它只取捨已有幀，
不回頭改本階段的 job，也不生成新素材。
如需品質複核，報告可把已有結果另行交給 `$short-drama-review`；不要在生產呼叫中自動啟動複核。
Dashboard 只負責展示這些檔案和執行摘要，不提供 adapter 設定或生產按鈕。

## 安裝維護

只有安裝、升級或排障時執行離線自檢；普通創作和生產準備不執行：

```bash
python3 scripts/selftest.py
python3 scripts/provider_adapters.py --selftest
```
