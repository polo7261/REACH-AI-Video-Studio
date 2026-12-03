# `voice-record-sheet.jsonl` 填寫模板

每行一條待錄臺詞。這份表是**劇本的投影，不是第二份臺詞權威**：`line_text` 必須逐字
等於 `source_ref` 指向的劇本塊，需要改詞就改劇本再重新投影，不在這裡改。示例值不是
預設答案；不適用的欄位刪掉，不要新增媒體任務、供應商或介面。

錄音的順序幾乎從不是劇情順序——通常按人物集中錄，所以**配音者失去的正是上下文**。
本表存在的理由就是把上下文補回去：他此刻知道什麼、對誰說、上一句是誰說的、這一句要
達成什麼。缺了這些，剩下的只是一串沒有處境的句子。

第一行宣告本表引用的上游快照，一個快照只寫一次：

```json
{"record_type": "sources", "schema_version": "1.0.0", "sources": {"screenplay-index": {"owner": "short-drama-write", "artifact": "劇集/EP001/screenplay-index.jsonl"}}}
```

其後每行一條待錄臺詞，`source_ref` 用 `src` 指向上面宣告的快照，加 `record_id` 指向其中的劇本塊：

```json
{
  "line_id": "VLINE-EP001-SC001-003",
  "episode_id": "EP001",
  "scene_id": "EP001-SC001",
  "speaker": "CHAR-<id>",
  "speaker_display": "<劇本里逐字寫的那個名字>",
  "line_text": "<逐字等於劇本塊原文的冒號之後部分>",
  "source_ref": {
    "src": "screenplay-index",
    "record_id": "BLK-EP001-SC001-D03"
  },
  "channel": "sync | dubbed | VO | OS",
  "lip_sync_constrained": true,
  "addressed_to": ["CHAR-<id>"],
  "preceding_line_id": "VLINE-EP001-SC001-002",
  "speaker_knows_now": "<此刻他知道什麼、還不知道什麼>",
  "tactic": "<質問 | 試探 | 收回 | 交換 | 拖延……：這一句要達成什麼>",
  "pronunciation_notes": [
    {
      "surface": "<多音字、生僻字、專名或數字>",
      "reading": "<確定讀法>",
      "decided_by": "creator | <role>:<stable-id>"
    }
  ],
  "target_seconds": null,
  "unresolved": []
}
```

## 欄位為什麼是這些

| 欄位 | 不寫會怎樣 |
|---|---|
| `source_ref` | 劇本改一句而表沒跟上，錄出來的是舊詞；繫結了塊 ID 才能切出劇本原位元組逐字比對 |
| `speaker` 與 `speaker_display` | 前者是資產身份用於繫結，後者是劇本里逐字寫的名字；只留一個就必然有一處對不上 |
| `channel` 與 `lip_sync_constrained` | 同期與配音、畫內與 VO 的可改餘地完全不同，混在一起就只能按最嚴的來。`channel` 必須與它投影的塊一致：`[VO]` / `[OS]` 塊只能記為同名聲道或 `dubbed`，畫內對白塊不能記成 VO/OS——校驗器判定，診斷碼 `VOICE_CHANNEL_DISAGREES_WITH_BLOCK` |
| `addressed_to` / `preceding_line_id` | 集中錄製時配音者不知道在對誰說、接誰的話，語氣只能靠猜 |
| `speaker_knows_now` | 同一句話在"已經知道"和"還不知道"下是兩種讀法，這是最常見的重錄原因 |
| `tactic` | 情緒詞（"憤怒"）不可執行；策略可執行。見對白工藝的策略庫 |
| `pronunciation_notes` | 專名與多音字在錄音棚裡是最貴的中斷；決定要在進棚前做完並留痕 |
| `target_seconds` | 有畫面時長約束的行要提前知道，不要在混錄時才發現塞不下 |

## 診斷碼

`voice_sheet_check.py` 報出的全部程式碼。它只判逐字投影與結構，不判配音表演。

| 程式碼 | 分級 | 判定者 | 含義 |
|---|---|---|---|
| VOICE_LINE_HAS_NO_ID | structural_invariant | validator | 配音行沒有 `line_id` |
| VOICE_LINE_ID_REPEATS | structural_invariant | validator | `line_id` 重複 |
| VOICE_CHANNEL_INVALID | structural_invariant | validator | `channel` 不是 sync / dubbed / VO / OS |
| VOICE_CHANNEL_DISAGREES_WITH_BLOCK | structural_invariant | validator | `channel` 與它投影的塊不符：畫外音塊記成畫內，或畫內對白記成 VO/OS |
| VOICE_SOURCE_REF_MISSING | structural_invariant | validator | `source_ref` 沒有指向任何上游快照 |
| VOICE_SOURCE_REF_UNDECLARED | structural_invariant | validator | `src` 在本檔案 `sources` 裡沒有對應條目 |
| VOICE_SOURCE_REF_UNRESOLVABLE | structural_invariant | validator | `record_id` 在劇本索引裡找不到 |
| VOICE_SOURCE_IS_NOT_DIALOGUE | structural_invariant | validator | 配音行投影的塊不是臺詞，也不是 `[VO]`/`[OS]` |
| VOICE_BLOCK_SPAN_INVALID | structural_invariant | validator | 索引記的塊跨度裝不進這份劇本，或落在半個字元上（索引已過期） |
| VOICE_BLOCK_IS_UNPARSEABLE | structural_invariant | validator | 臺詞塊不符合文件寫明的行語法 |
| VOICE_LINE_TEXT_DIVERGED | structural_invariant | validator | `line_text` 與劇本原位元組不一致——**以劇本為準** |
| VOICE_SPEAKER_DIVERGED | structural_invariant | validator | `speaker_display` 與劇本里寫的名字不一致 |
| SOURCE_ENTRY_IS_INCOMPLETE | structural_invariant | validator | `sources` 裡的條目缺 `owner` 或 `artifact` |

## 邊界

- **本表不擁有臺詞文字、說話人和資訊許可權**，它們屬於劇本；本表也不擁有逐鏡的音訊實現
  （空間化、層級、與畫面的對位），那屬於影片提示詞環節，本表只引用不復制。
- 表裡出現與劇本不一致的文字時，**劇本為準**，把差異作為 `unresolved` 記下來交給
  負責人，不要就地"順一下"。
- 本表不生成音訊、不呼叫任何語音服務，也不從文字判斷成品音質；實際 TTS 交給
  `$short-drama-produce`，並須在看到本次任務預覽後明確確認。
