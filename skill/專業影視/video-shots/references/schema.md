# shots.json 結構

一層：**片 → 鏡頭（shot）**。沒有段、沒有場——拉片拆的是成片，成片裡只有鏡頭。

```json
{
  "source": "demo-video.mp4",
  "title": "啥是AI",
  "lang": "zh",
  "meta": { "durationSeconds": 202.9, "fps": 30, "width": 1680, "height": 720, "aspect": "7:3", "codec": "h264", "hasAudio": true },
  "params": { "sceneThreshold": 0.15, "minShotSeconds": 0.3 },
  "seedCuts": [0.9, 1.23, 2.97, "…檢測到的全部切點"],
  "manualCuts": [63.5, 127.37],
  "cast": [ { "id": "P1", "name": "老太太", "note": "主角" } ],
  "shots": [ { "…": "見下" } ]
}
```

## 機器字段：模型不許改

這四類字段由 `seed` / `recut` 寫入，**改了就等於偽造證據**：

| 字段 | 來源 |
| --- | --- |
| `meta` | ffprobe |
| `seedCuts` | ffmpeg 場景檢測的原始切點（含被並掉的碎片，備查） |
| `shot.start` / `shot.end` / `shot.seconds` | 切點相減，兩位小數 |
| `shot.motion` | 該區間逐幀差分的中位數（兩端剔除，避開切點尖峰） |

要改邊界只有一條路：**`recut --split` / `--merge`**。它會重編號、重算時長、重算實測運動，
並把補的刀記進 `manualCuts`。手改必漏一處，門會當場點名。

## shot（鏡頭）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `id` | string | 鏡號 `S01`：兩位補零、從 1 起、**按順序連號**。它是關鍵幀文件名（`S01a.jpg` / `S01b.jpg`） |
| `start` / `end` | number | 起止秒，兩位小數。**相鄰鏡頭首尾相接**，首鏡從 0 起，末鏡收在片長 |
| `seconds` | number | `end − start`。冗餘存一份是為了讓門能對賬 |
| `motion` | number\|null | 實測幀間變化中位數。短鏡可能為 null（採樣點不夠） |
| `size` | enum | 景別，見 `taxonomy.md`。黑場與字卡用 `none` |
| `category` | enum | 鏡頭類別——這一鏡幹什麼活 |
| `camera` | enum | 運鏡。**和 `motion` 對賬**：聲稱大幅運鏡卻實測不動，門攔 |
| `transitionIn` | enum | 這一鏡**怎麼進來**的，可省略（等於 `cut`） |
| `subjects` | string[] | 畫內人物的 `cast` 編號；空鏡給空數組 |
| `frame` | string | **畫面描述**，12 字起，寫看得見的東西。空話詞表和廢話開頭都會被攔 |
| `onscreenText` | string | 畫面上不是臺詞的文字：片名、字卡、界面文字。可空 |
| `audio` | string | 臺詞、旁白、關鍵音效。**燒錄的對白字幕算臺詞寫這裡** |
| `rhythm` | enum | **節奏角色**：這一鏡為什麼留得住人（`hook` / `setup` / `build` / `beat` / `turn` / `payoff` / `breath` / `close`）。**可選，但標了就得整片標全** |
| `rhythmNote` | string | 節奏理由，一句話。寫觀眾這一刻看到什麼、為什麼不划走。標了 `rhythm` 就必須寫 |
| `note` | string | 備註，可選。短於 `minShotSeconds` 的鏡頭**必須**寫（說明是閃切還是檢測碎片） |

## params

全部可省略，省略走預設值。按片子調的通常只有前兩個。

| 字段 | 預設 | 作用 |
| --- | --- | --- |
| `sceneThreshold` | 0.3 | 場景檢測閾值。**暗戲、慢片要往下調**（0.15 左右），快切廣告可以往上 |
| `minShotSeconds` | 0.3 | 短於它的碎片在 seed 時並進上一鏡 |
| `boundaryTolerance` | 0.05 | 相鄰鏡頭首尾相接的容差 |
| `endTolerance` | 0.25 | 末鏡收尾對片長的容差 |
| `cutTolerance` | 0.1 | 鏡頭邊界對齊 `seedCuts` / `manualCuts` 的容差 |
| `staticMaxMotion` | 1.5 | 實測低於它 = 畫面幾乎沒動（運鏡門的攔截線） |
| `busyMinMotion` | 12 | 實測高於它 = 動得厲害（只出提示，不攔） |
| `motionGateMinSeconds` | 1 | 短於它的鏡頭不查運鏡（採樣點太少，一個尖峰就能翻案） |
| `minFrameChars` | 12 | **中文**畫面描述的最低字數 |
| `minFrameWords` | 8 | **英文**畫面描述的最低詞數。按描述本身的語言選用哪一條 |
| `minRhythmChars` | 8 | 中文節奏理由的最低字數 |
| `minRhythmWords` | 5 | 英文節奏理由的最低詞數 |
| `hookWindowSeconds` | 5 | 開篇多少秒內該出現鉤子（**只提示不攔**） |
| `flatRun` | 6 | 連續多少鏡同一個節奏角色算「節奏平」（**只提示不攔**） |
| `trackHz` | 5 | 運動曲線採樣率 |
| `frameDir` | `frames` | 關鍵幀目錄 |

## 運動曲線 track.json（單獨一份）

```json
{ "hz": 5, "values": [7.4, 8.9, 14.4, "…每 0.2 秒一個點"] }
```

**不進 shots.json**——它有上千個數字，混在工作稿裡只會礙事，還容易被改壞。
`validate` 和 `render` 用 `--track` 掛上；不掛就**明說跳過運鏡實測對賬**，其餘門照跑。

曲線的含義：相鄰採樣幀縮到 64×36 之後的逐像素差分均值。值越大畫面變化越劇烈——
**它不區分是機位在動還是主體在動**，所以門只攔一個方向（見 `taxonomy.md` 的實測檔）。

## 關鍵幀

每鏡兩張，都由 `frames` 命令抽：

- `frames/S01a.jpg`——鏡頭**起手**（進入 15% 處，避開轉場幀）
- `frames/S01b.jpg`——鏡頭**收尾**（85% 處）

**a 和 b 對照著看就是運鏡**：取景變了是推拉搖移，取景沒變只有人動了是固定機位。
`sheet` 把 a 表和 b 表各拼成聯繫表，一屏看二十幾個鏡頭，比一張張翻快一個數量級。
