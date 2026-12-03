# 開發階段契約

## 目錄

- [獨立執行與專案整合](#獨立執行與專案整合)
- [所有權邊界](#所有權邊界)
- [製作形態需要什麼](#製作形態需要什麼)
- [本階段規則](#本階段規則)

本檔案是本技能的自包含契約：預檢、所有權、形態輸入與規則表都在這裡，
不需要讀取其他技能的檔案。

## 獨立執行與專案整合

本技能可以單獨安裝並執行；下面幾條說明專案工具存在時怎樣整合。

1. **讀取直接輸入**：只讀取使用者明確提供或當前任務實際需要的檔案，不批次載入整個專案。
2. **可選專案整合**：若存在 `short-drama.json` 且 core 專案工具可用，可以執行
   `python3 <core>/scripts/project_tool.py status <project>`，使用返回的目錄佈局和語言設定；
   core 不可用時，直接基於已提供輸入產出本階段檔案。
3. **可選釋出生命週期**：專案工具可用時，用 `publish` 原子釋出並用 `--input <path>`
   宣告直接輸入；`accept`、`review` 與 `package` 繼續承擔確認、複核與交付。
4. **保持職責分離**：創作者確認、內容修訂和複核是不同動作；reviewer 提修改要求，負責人改檔案。

## 所有權邊界

- **本階段擁有**：系列承諾、衝突引擎、弧線、已規劃的單集契約；已規劃的知識/目標/關係/
  交接狀態；改編取捨與題材選擇。
- **本階段繼承**：創作者已接受的方向、約束、題材與受眾承諾。
- **本階段不越權**：不寫逐鏡事實，不指定供應商欄位，不代替劇本決定場景怎麼演。劇本環節
  只投影本契約，不復制它；契約變化時由本階段發出修訂，讓下游重新整理引用。

## 製作形態需要什麼

視覺風格不是貼在提示詞前面的標籤。創作者已接受的視覺方向與製作形態由專案層決定並傳入，
**本技能不載入形態卡，也不自行選擇形態**；本節只說明本階段需要形態回答什麼、以及拿到
答案後投影成哪些欄位。

形態決定屬於 `craft_default`：創作者說明理由即可覆蓋。形態不能創造新的
`structural_invariant`，也不能改寫身份、地理、持物歸屬與可讀文字政策。審查者不得單憑
形態偏好阻斷交付。

不要用“加一句風格字首”處理形態差異。字首隻改變檢索標籤；形態改變的是**必須出現和
可以省略的欄位**，只有後者會被執行，也只有後者能被審查。

本階段要向形態決定問三件事，答案寫進創作簡報，不寫進劇本：

- **敘事職責**：這種形態要幫觀眾更快看懂什麼、感到什麼——不能只寫“高階”“電影感”。
- **運動預算**：哪些段落必須全動作，哪些可以靠保持姿態、區域性迴圈、視差或剪輯完成。
  這直接決定分集地圖裡哪些場面寫得起、哪些要換寫法。
- **未決試驗**：哪些形態能力還沒驗證過，需要先做小樣。

本階段新增：敘事職責、形態假設、運動預算與未決試驗。不產出形、材質、光或鏡頭層欄位。

## 本階段規則

### `STY`

| ID | Class | Knowledge |
|---|---|---|
| STY-01 | craft_default | State the promise as protagonist, pursuit, costly opposition, and recurring payoff. |
| STY-02 | craft_default | Build a repeatable conflict engine whose pressure can change power, knowledge, relationship, exposure, cost, or time. |
| STY-03 | reviewed_invariant | A beat/episode escalation must change a story state rather than repeat the same pressure louder. |
| STY-04 | craft_default | Enter with pressure active and deliver part of the promised payoff before the outgoing hook. |
| STY-05 | structural_invariant | Incoming/setup/payoff references resolve to known records or are explicitly unresolved. |
| STY-06 | taste_option | Hook, arc shape, episode count, and climax position follow the creator's format. |
| STY-07 | reviewed_invariant | Character/scene merges preserve dramatic function, knowledge permissions, relationship position, and causal bridges. |
| STY-08 | craft_default | Translate exposition through consequential behavior, evidence, spatial pressure, or dialogue strategy before adding neutral explanation. |
| STY-09 | reviewed_invariant | A reveal/reversal grows from established facts and changes a plan, explanation, relationship, or costly choice. |
| STY-10 | craft_default | Establish the recurring-payoff promise once the opening pressure makes it legible; an opening may imply, delay, or state it according to genre and creator intent. Plan each outgoing hook from the episode's local result rather than repeating a type by quota. |
| STY-11 | craft_default | Build only the prior-world reservoir needed to predict present choices, then enter where an established strategy begins to create visible cost. |
| STY-12 | reviewed_invariant | Claimed character progression cites a pressure test, choice or retreat, local result, cost, and changed visible strategy. It is recorded once per character in the story engine, not restated in every episode record; the episode carries only the local result and the outgoing pressure it produced. |
| STY-13 | reviewed_invariant | Each episode produces a local dramatic result before its outgoing hook; serialization cannot rely only on pausing an unfinished action. |
| STY-14 | craft_default | Maintain compact serial memory for character strategy/state, relationships, information permissions, setup debt, rhythm, and exact handoff. |
| STY-15 | reviewed_invariant | Calibrate each information release to what its visible carrier directly supports, while keeping unproved identity, cause, motive, or mechanism explicit as unresolved inference. |
| STY-16 | craft_default | Before scene work, estimate each planned episode's shot and duration magnitude from the project's own accepted ratios, and resolve order-of-magnitude outliers in the map; the estimate informs the creator and never blocks delivery. |
| STY-17 | reviewed_invariant | A premise device separates its creator-accepted contract (scope, failure conditions, cost, whether its own declarations are reliable) from in-fiction disclosure; the contract is accepted before the device first takes effect, while disclosure may lag, stay partial, or be misstated by a character or the device itself. Every later device ability or exemption traces to a contract clause—an untraceable one is retroactive widening—and the audience not yet knowing every boundary is never itself a defect. |
| STY-18 | structural_invariant | A multi-episode source is read through an exact-byte episode index that `verify` checks against the current source — total length, span validity, ordering, and line/byte agreement — so an edit that changes any length is reported. A same-length rewrite in place is not, and source drift still invalidates every old span, so whoever edits the source re-indexes it. Resume derives missing IDs from the current episode map rather than a last-completed guess. |
| STY-19 | craft_default | For a multi-episode source, the Agent chooses each batch from this file's measured episode spans, semantic complexity, and available context, then reads only the current slices and compact accepted handoff; no fixed episode quota substitutes for that judgment. |
| STY-20 | craft_default | Name each unit's repeating mechanism, the payoff the audience can expect from every run of it, and the condition under which the loop ends; the first run demonstrates the mechanism in full so later runs pay off on recognition, and each further run changes the opponent's knowledge, the execution difficulty, the mechanism's scope, who is now aware, or which retreat is closed. |
| STY-21 | craft_default | Retire a loop deliberately—close it, remake one of its premises, or hand it to another character—before opening the next one, and carry the stake, deadline, and exit cost forward instead of rebuilding urgency from zero; a new loop opened alongside an unsettled one weakens both. |
| STY-22 | craft_default | When returning to a long source for detail while writing downstream, retrieve with an event anchor—character plus place/object plus the current action or conflict—rather than a recurring concept term; read back the matched span instead of writing from the search summary; and before use, check the excerpt's knowledge state against the episode's entry state, treating anything ahead of it as reference only. Recall fills in detail for an accepted contract and never adds plot. |
| STY-23 | reviewed_invariant | A source fact the brief registers as unchangeable is either realized on screen inside the episodes this round covers—named in the episode record and present in that episode's screenplay—or explicitly deferred to a named episode. A visible carrier an episode record declares must actually appear in that episode's screenplay; a carrier that only works as a comparison needs both of its halves staged. Registering a fact is not paying it off. The suite runs no mechanical check for this; the reviewer cites the brief and the episode record against the screenplay. |
| STY-24 | reviewed_invariant | Each episode's directional turn and its payoff inside that episode name one concrete visible action -- who did what -- rather than only the function or state change it achieves; an opposing force's leverage is likewise written as something it has done or will do. The suite runs no mechanical check; the reviewer cites the function against the visible action that carries it, and a function with no such action is the defect. It does not require a full scene. |

規則分級由高到低：`structural_invariant`（結構缺陷，阻斷）、
`reviewed_invariant`（需證據判斷）、`craft_default`（常用做法，可覆蓋）、
`taste_option`（創作者選擇，不作缺陷）。創作者已接受的事實優先於本表。
