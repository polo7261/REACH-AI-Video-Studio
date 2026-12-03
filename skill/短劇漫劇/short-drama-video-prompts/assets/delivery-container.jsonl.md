# `delivery-containers.jsonl` 填寫模板

每行一個交付容器物件。容器只是**已接受鏡頭的排布方式**：它記錄哪些鏡頭按什麼順序裝進
同一個交付單位，以及由此得出的容器時長。它不擁有鏡頭邊界、目的、起止狀態或時長——
這些仍屬分鏡；容器只引用它們並做加法。

只有創作者宣告瞭分段或多鏡打包的交付方式時才需要本檔案；單鏡交付不必建立容器記錄，
`VID-13` 在那種情形下由運動規格自身的鏡頭時長滿足。

檔案第一行是 `sources` 宣告：每個上游快照在這裡寫一次 `owner`、`artifact` 和已接受的
`artifact`，後面的記錄用它的 key 引用。key 用產物檔名派生的短小寫名字，在本檔案內穩定且唯一。

```jsonl
{"record_type":"sources","schema_version":"1.0.0","sources":{"shots":{"owner":"short-drama-storyboard","artifact":"劇集/<EP>/storyboard/shots.jsonl"},"motion-specs":{"owner":"short-drama-video-prompts","artifact":"劇集/<EP>/storyboard/motion-specs.jsonl"},"short-drama":{"owner":"creator","artifact":"short-drama.json"}}}
```

其後每行一個容器記錄，引用寫 `src` 加它指向的記錄 `record_id` 或欄位 `field`：

```json
{
  "container_id": "CONT-<stable-id>",
  "status": "candidate",
  "production_profile_ref": {
    "src": "short-drama",
    "field": "/creator_authority/production_profile"
  },
  "members": [
    {
      "order": 1,
      "shot_ref": {
        "src": "shots",
        "record_id": "SHOT-<id>"
      },
      "motion_ref": {
        "src": "motion-specs",
        "record_id": "MOTION-<stable-id>"
      },
      "accepted_duration_ref": {
        "src": "shots",
        "record_id": "SHOT-<id>",
        "field": "/duration_seconds"
      },
      "accepted_duration": "<從 accepted_duration_ref 讀到的值，投影不改寫>",
      "location_binding_ref": {
        "src": "shots",
        "record_id": "SHOT-<id>",
        "field": "/location_binding"
      },
      "asset_bindings_ref": {
        "src": "shots",
        "record_id": "SHOT-<id>",
        "field": "/asset_bindings"
      }
    }
  ],
  "container_duration": "<各成員 accepted_duration 之和>",
  "membership_basis": {
    "source_order_contiguous": "<true | 說明為什麼不連續及去向>",
    "binding_chain_equal": "<true | 說明哪一位成員的繫結不同、以及為什麼仍同容器>",
    "scene_boundary_not_crossed": "<true | 說明跨越原因與已接受依據>"
  },
  "unresolved": [],
  "provenance": "creator_project"
}
```

## 結構校驗點

`VID-13` 靠這條記錄本地可證，不依賴閱讀渲染文字。帶 ✓ 的由 [container_check.py](../scripts/container_check.py) 判定，其餘由審查者判定——此前這份清單整體寫成「本地可證」，而指令碼只實現了其中兩項：

1. ✓ `members[]` 非空，`order` 唯一、連續、升序；
2. 每條引用的 `src` 在本檔案 `sources` 宣告裡找得到對應條目；
3. ✓ 每個成員的 `accepted_duration` 等於其 `accepted_duration_ref` 解析後指向的分鏡值；
4. ✓ `container_duration` 等於各成員 `accepted_duration` 之和；
5. 每個成員的 `motion_ref` 指向的運動規格，其 `shot_ref` 與該成員 `shot_ref` 解析到同一鏡頭記錄；
6. **逐成員**解析 `location_binding_ref` 與 `asset_bindings_ref`，各成員解析結果相同時
   `binding_chain_equal` 才能為 `true`；只引用其中一條成員記錄不構成證明。
7. ✓ `membership_basis` 三項都有結論，未成立的寫進 `unresolved`，不留空。

任何一項不成立即為結構缺陷，按主技能的 `stale` 與恢復流程處理，不在渲染文字裡補救。

## 依賴方向是單向的

容器 → 運動規格 → 鏡頭，**不存在反向的檔案引用**。運動規格不帶 `container_ref`：
兩端在各自 `sources` 裡互相宣告對方會形成環：依賴方向必須單向，否則誰都不能先落盤。
文字上寫“只讀”不能消除這個環。

要從一個鏡頭反查它屬於哪個容器，掃描容器記錄的 `members[]`，不在運動規格里存副本。

## 與其他記錄的關係

- **運動規格**：每條運動規格仍然只繫結一個 `shot_ref`，且不感知容器的存在。
- **渲染文字**：`video-prompts.md` 的容器一節由本記錄派生，是快取，不是權威；文字與本
  記錄不一致時以本記錄為準。
- **成員時長**：一律是分鏡的只讀投影。要改時長就改分鏡，然後重算 `container_duration`；
  不得在容器裡直接改數。
- **成員資格判據**：語義部分見 `references/delivery-profile.md` 的多鏡容器成員資格；
  本檔案只負責讓判據的結論可被引用與核對。

複製後刪除不適用的可選欄位。容器不跨越已接受的場次或時間跳躍；省略、閃回分支與宣告過的
蒙太奇各自單獨成容器。
