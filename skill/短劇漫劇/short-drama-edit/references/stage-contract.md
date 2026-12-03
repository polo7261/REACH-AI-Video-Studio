# 剪輯階段契約

本階段只擁有 `劇集/<EP>/剪輯單.md` 中的 `CUT-...` 項、交付規格章節，以及渲染到
`劇集/<EP>/製作成果/成片/` 的成片與中間檔案。它繼承鏡序、鏡頭職責、臺詞原文和已生產的素材
位元組，不回寫劇本、視覺設定、分鏡或影片提示詞。

剪輯單記錄素材取捨、時間與後期處理。可以縮短、重排或省略素材，但不回寫上游的臺詞、
鏡頭職責和狀態；確需改變故事內容時交由上游修訂。

## 本階段規則

### `EDT`

| ID | Class | Knowledge |
|---|---|---|
| EDT-01 | structural_invariant | Every `CUT-...` binds one existing `MOTION-...` and one currently readable media file; a cut with no material source cannot exist. |
| EDT-02 | structural_invariant | 入點, 出點 and 時長 are self-consistent (`出點 - 入點 == 時長`), non-negative, and the 出點 does not exceed the source file's measured duration. |
| EDT-03 | structural_invariant | Editing selects and orders existing frames. It never rewrites dialogue, shot purpose, start/end state, or any upstream declared duration; a needed semantic change is reported to the owning document instead. |
| EDT-04 | reviewed_invariant | Dialogue retained in the film remains audibly complete. Picture may cut during a line if the sound remains continuous and the narrative is clear. Separate picture and audio editing requires an external tool; the built-in renderer trims them together. |
| EDT-05 | structural_invariant | When subtitles are requested, every retained spoken line has a cue derived verbatim from the screenplay; punctuation may follow subtitle convention. Transcription locates speech but does not replace the source text. |
| EDT-06 | structural_invariant | Two cuts drawn from the same source file do not overlap in source time. Deliberate repetition is declared as repetition and states why the second appearance still earns its place. |
| EDT-07 | reviewed_invariant | Each cut's in-point and out-point land inside that material's usable band, and 取捨 names what is visible at each boundary rather than citing an abstract need for pace. |
| EDT-08 | craft_default | Check adjacent cuts for unintended visual jumps and duplicated information. Similar framing, deliberate repetition and jump cuts are valid when they serve the accepted narrative. |
| EDT-09 | craft_default | Do not mechanically redistribute trimmed time. Extend another beat only when its performance or readability benefits, and preserve explicit delivery-duration requirements. |
| EDT-10 | reviewed_invariant | Listen to joins for unintended changes in ambience or music. Use an appropriate documented audio treatment when needed; the built-in renderer does not execute prose mixing instructions. |
| EDT-11 | reviewed_invariant | Record unused shots with a reason: missing material, unusable quality, or an intentional narrative omission. |
| EDT-12 | craft_default | The delivered film is loudness-normalized to one declared target, and burned subtitles are the default for vertical short drama. |
| EDT-13 | craft_default | Distinguish a reference target from a required delivery duration. Report the gap and satisfy a fixed requirement or identify the material needed to do so. |
| EDT-14 | taste_option | Cut rhythm, whether a beat is held or clipped, and whether a moment repeats are creator choices; the suite records them and does not treat any of them as defects. |
| EDT-15 | structural_invariant | Rendering, duration match and file existence are technical outcomes. None of them may be reported as a statement about whether the film is good; quality goes to review or to the creator. |
| EDT-16 | reviewed_invariant | Compare shots within the same scene and lighting state using comparable image regions. Record corrections, then inspect the output. Whole-frame averages alone do not establish a mismatch; intentional lighting changes are valid. |
| EDT-17 | structural_invariant | After material is regenerated, re-measure the spoken spans and update its subtitle windows before rendering. The material-mtime warning is a prompt to check, not proof of alignment. |
| EDT-18 | taste_option | Optional grain is declared once in the delivery spec and applied dynamically after assembly by the built-in renderer. Its supported range is a tool limit, not a quality standard; other treatments may use external grading tools. |

規則分級由高到低：`structural_invariant`（結構缺陷，阻斷）、
`reviewed_invariant`（需證據判斷）、`craft_default`（常用做法，可覆蓋）、
`taste_option`（創作者選擇，不作缺陷）。創作者已接受的事實優先於本表。

## 與上游階段的分工

| 問題 | 歸屬 |
|---|---|
| 這句臺詞該怎麼說 | `劇本.md` |
| 這一鏡承擔什麼、起終狀態是什麼 | `分鏡.md` |
| 這一鏡怎麼動、生成時說什麼 | `影片提示詞.md` |
| 這一段素材怎麼來的、花了多少錢 | 生產執行記錄 |
| **這一段素材哪幾幀進成片** | **`剪輯單.md`** |
| 成片好不好看 | 審查，或創作者本人 |

生成結果與上游宣告不符時，剪輯記錄事實並取捨，同時把不符點名報告；不在剪輯單裡修改上游宣告
來讓它們看起來一致。
