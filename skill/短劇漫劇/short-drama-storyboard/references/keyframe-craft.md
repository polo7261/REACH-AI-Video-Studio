# Frozen Keyframe Craft

## 目錄

- [Boundary and instant tests](#boundary-and-instant-tests)
- [Purpose](#purpose)
- [Ordered recipe](#ordered-recipe)
- [尾幀：什麼時候可以有，以及它換來什麼代價](#尾幀什麼時候可以有以及它換來什麼代價sht-17)
- [Start-only drafting discipline](#start-only-drafting-discipline)
- [Static test](#static-test)

## Boundary and instant tests

- `SHT-05` — Project exactly one accepted shot boundary and bind the exact
  Character/Look, Location/View, and Prop/State variants visible there.
- `SHT-06` — Describe one freezeable instant. Ordered action, expression arcs,
  camera movement, and transforming weather belong to motion, not the keyframe.

## Purpose

Describe one frame that can exist at a single instant and accurately anchors the
accepted shot. A keyframe is not a compressed video prompt.

## Ordered recipe

1. **Purpose:** what the audience must notice now.
2. **Focal subject:** exact asset and variant IDs.
3. **Frame:** shot size, angle, lens intent, aspect-aware composition.
4. **Geography:** Location/View, fixed anchors, foreground/background zones.
5. **Boundary projection:** exact start position, body facing, pose, gaze, hands,
   held props. Give body facing for every person — it fixes which screen side they
   hold and which side the next reverse cuts from; `gaze` does not cover it. Add
   head facing only when it differs from body facing.
6. **Performance instant:** one visible expression/tension state, not an arc.
   Pick a channel the current shot size can actually read — gaze, breath, body
   set, object handling, or a held decision. A wide shot cannot carry an eyelid;
   a close-up cannot carry a full-body retreat. Naming only the emotion ("憤怒")
   leaves the translation to a downstream stage, and the keyframe is the first
   frame — a mistranslation there is wrong from frame one.
7. **Light and atmosphere:** inherit accepted direction/time/weather; add only
   frame-relevant detail.
8. **Text policy:** readable/symbolic/blank/postproduction for visible surfaces.
9. **Exclusions:** contradictions or drift likely for this frame.

Identity and boundary facts remain source references. The keyframe owns focal,
composition, camera/lens, frame-only staging, and exclusions.

### 寫完之後過一遍可渲染檢查

判據是一句話：**接手的人能不能照著畫出來，而不用自己發明任何事實**。逐條對照，
缺哪條補哪條——這些不是可選修辭，缺一條執行端就得替你決定一次：

| 必須寫出來 | 缺了會發生什麼 |
|---|---|
| 每個人在哪、彼此距離多少（"站在他正前方約兩步"） | 人物間距逐鏡漂移，觀眾讀成換了場地 |
| 前景、中景、背景各有什麼 | 縱深塌成一層，主體貼在背景上 |
| 視線該落在哪（本鏡的視覺重點） | 畫面平均用力，觀眾不知道該看誰 |
| 構圖方式與景別 | 同一場每鏡構圖隨機，剪不到一起 |
| 機位在軸線哪一側、俯仰角度、焦段意圖 | 越軸；正反打方向對不上 |
| 光從哪來、什麼質感 | 同場光位逐鏡跳變 |
| 每個在場者的姿態、朝向、手部、持物 | 下一鏡接不住，道具憑空易手 |
| 哪些與上一鏡相同 | 執行端把"沒寫"讀成"可以變" |

最後一條最容易漏，也最便宜：與上一鏡一致的部分**寫一句"與上一鏡相同"即可**，
不必重述細節；真正變了的才展開寫。這一句是連續性的承載點。

**寫緊**：一件事只說一次，能並進一句就不另起一句。上表十二項寫滿大約五百字就夠；
寫到八百字往上，多出來的通常是連線詞、鋪墊句和把同一件事換個說法再說一遍——它們不增加
可渲染的事實，卻按字數付費。檢查辦法：刪掉任意一句，如果畫面沒有變得更不確定，那句就是
多的。

寫出來是這樣（合成材料，四百餘字覆蓋上表全部十二項）：

```text
豎屏 9:16 中近景。機位在軸線左側、高約一米二，平視略低約五度，中焦 50mm。前景是長凳
扶手與半張溼報紙（佔下緣約六分之一）；中景是兩人對峙；背景是虛焦的候車牌。三分構圖，
她落在右三分線上。她：坐長凳右端，雙手交疊壓膝，身體朝向正前，視線落在對方鞋尖，
無持物。人物乙：站她正前方約兩步、略偏畫面左，雙手插袋，身體朝向她，頭略偏向出口。
光自畫面右上頂棚縫隙斜下為主光（硬），左側留暗，無補光。視覺重點在她壓膝的雙手——
本鏡唯一不動的東西。位置與持物與上一鏡相同，只有她的視線從水窪移到對方鞋尖。
排除：無動作過程，無雨絲拖影。
```

Every visible entry the finished frame carries is listed in the shot's required
`視覺依據` field, resolving to a real `視覺設定.md` entry; an `IMG-...` prompt item
in `圖片提示詞.md` is a separate axis and does not stand in for it, and
`視覺設定.md` itself does not define `IMG-...` IDs. Write that list from the
finished frame, not from the shot's intent — the subject that gets missed is the
one that entered the composition while the frame was being written. A frozen frame may determine whether the surface
is legible in this composition; it may not replace the exact wording or policy
with an untraceable prose instruction. If the policy is still undecided, say so
instead of inventing a hidden candidate state.

## 尾幀：什麼時候可以有，以及它換來什麼代價（`SHT-17`）

預設每鏡一張關鍵幀，凍結的是 start。但首尾幀接續是 AI 影片裡最常用的工作流之一：把首幀
和尾幀一起交給執行端，中間由它補。套件此前沒有尾幀的位置，於是這條路要麼走不通，要麼被
私自繞過——後者更糟，因為繞過時尾幀往往是**獨立畫出來的**，它就成了第二個終點權威，與
鏡頭 `end_boundary` 各說各話。

**`structural_invariant`**：關鍵幀記錄必須宣告 `boundary_role`（`start` 或 `end`），
`boundary_ref` 指向同一鏡頭對應的那個邊界欄位。**尾幀是 `end_boundary` 的投影，
不是新的終點事實**——它與首幀對 `start_boundary` 的關係完全一樣：可以決定這一幀怎麼構圖、
用什麼景別鏡頭、光怎麼落，不能決定人在哪、手裡有什麼、看著誰。尾幀與鏡頭終點不一致時，
錯的是尾幀。

每鏡的關鍵幀數量**不是固定的**。預設一張首幀；只有當交付工作流真的要消費尾幀時才加一張，
不為湊齊而畫。補尾幀不改變 `SHT-10`：首幀仍然只能寫 start 事實，尾幀只能寫 end 事實，
兩張各自守自己的邊界，不互相借用。

**代價要說清楚：交出一對首尾幀，等於把兩幀之間的運動交給了執行端插值**。 而運動路徑本來
是運動規格擁有的東西。所以選了首尾幀接續的鏡頭，其運動規格不是"照舊再寫一遍"，而是被
兩端夾住了：它仍然要寫清中間必須發生什麼（動作順序、對白落點、攝影機行為），但要意識到
執行端會優先滿足兩端的畫面一致性。因此——

- 中間必須被看到的動作**不要只靠插值兌現**。如果一個動作是本鏡存在的理由，兩端之間沒有
  任何東西保證它會發生，就該拆鏡，或者讓該動作落在其中一端。
- 兩端差異越大，插值越自由，中間越不可控。首尾幀接續適合"狀態改變清楚、路徑無所謂"的
  鏡頭（轉身、遞交完成、坐下），不適合"路徑本身是戲"的鏡頭。
- 終點報告仍然對照鏡頭 `end_boundary`，不對照尾幀。尾幀只是它的投影，不能自證到達。

## Start-only drafting discipline

**`SHT-10 · reviewed_invariant`**: rendered keyframe prose may contain only facts
from the boundary that frame declares. 首幀寫進任何由運動或終點首次產生的事實是漂移；
尾幀寫進在它之前就已經消耗掉的事實同樣是漂移。兩幀各守各的邊界，不互相借用。

Keyframe 預設是 shot start，不是“本鏡最有戲的時刻”。為避免把 end 提前：

1. 先明確本幀凍結 `SHOT-...` 的起點，草擬正文時暫不讀終點與運動描述；
2. 只填 start 已成立的 position/pose/gaze/hands/held props/visible state；
3. 再與 end 做“新出現事實”差集；差集中的事實不得出現在 keyframe prompt；
4. 寫完 Markdown 後從自然語言反向提取手位、持物、目光和可見狀態，與鏡頭起點再比一次；
   不能只看條目說明而忽略真正交付的正文。

反例：start 是“右手空置、看對方”，end 是“右手握鈴繩、看門”。凍結幀寫
“手已握鈴繩”即使很好看，也屬於 boundary drift。

## Static test

Ask: could a still photographer capture every described fact at once?

Move these to motion:

- ordered verbs (先、再、隨後、最終);
- expression changing from A to B;
- camera push/pan/track over time;
- entering/leaving/turning/reaching sequences;
- dialogue delivery arc or sound progression;
- light/weather transforming during the shot.

A single held pose may imply tension, but it must not require several moments.

## Prompt economy

Do not restate full character or location 設定集s. Bind accepted variants and
repeat only facts the frame needs to prevent ambiguity: distinguishing anchor,
current Look, crucial spatial anchor, held prop, light direction, text state.

Generic “cinematic, 8K, masterpiece” language cannot replace subject identity,
geography, composition, or continuity.

## Failure examples

- incompatible Looks appear in the same frame;
- “turns, runs, then looks back” appears in a still;
- the start hand/prop differs from the shot boundary;
- background changes location identity or orientation;
- light direction resets without source change;
- readable evidence is paired with no-text;
- prompt lists subjects but not their spatial relationship;
- framing has no focal hierarchy.
- structured projection matches start but rendered prompt describes a fact that
  first appears in the shot end or motion.
