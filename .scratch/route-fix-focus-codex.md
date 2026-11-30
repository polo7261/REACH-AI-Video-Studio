# fix/workbench-route 審查（Codex r2）——r1 兩項 P2 關閉驗證

**r1 判定 VERDICT: FAIL（2 P2）。本輪只驗這 2 項是否關閉**；其餘 3 點（純讀、授權、下拉）r1 已通過，
影片封面方案 A 已通過，除非你發現新問題才需重提。全程唯讀。

## r1 P2-1（導向正確性）→ 修法

`reach_video/store.py` `_routing()` 約 L268-273：恢復原「last_workspace=workbench 通用分支」——
在 `src == "workbench"` 一律回工作台的新分支之後，保留
`if last_ws == "workbench" and sessions and (not last_sid or last_sid in sessions): return {"workspace":"workbench","sid": last_sid or latest_sid, "conv": None}`。
故 studio/director/canvas 來源＋last_ws=workbench＋有效 session → 回工作台＋還原 sid（原行為不變）。
回歸測試 `tests/test_home_zones.py` `test_studio_source_with_workbench_last_workspace_keeps_branch`
（studio/director/canvas 三來源皆驗 workspace=workbench＋restore_sid）。
文件 `docs/design/smart-project-router.md` 測試表同步（新增「last_workspace=workbench（來源不限）→ workbench＋last_session_id」列）。

**驗證要求**：對 store.py `_routing` 重跑導向矩陣（至少：src=studio/director/canvas＋last_ws=workbench＋session 在 → workbench＋sid；
src=workbench＋last_ws=canvas/studio → workbench；各 last_ws 失效回退）確認語義與 origin/main 原分支一致，且無新矛盾。

## r1 P2-2（按鈕語義）→ 修法

`static/workbench.js` `doToProject()` 約 L562：「加入既有專案」成功分支（else）改為
`await refreshProjects(); renderDoc(); updateHeader();`——送入成功後摘要刷新，`canvas_has_content` 翻 true，
下一步按鈕立即切「繼續在畫布製作」（`updateHeader` 約 L655-663 兩態綁定不變）。
隔離 E2E 新案 `tests/e2e_route_fix.spec.js` 「送入 Canvas 成功後 → 下一步按鈕立即切繼續在畫布製作」（通過）。

**驗證要求**：追 doToProject 成功路徑（created 現有 / else 分支）確認兩處都刷新 `st.projects` 後再 updateHeader；
確認 updateHeader 的按鈕兩態讀的是刷新後的 `p.canvas_has_content`。

## 順手修（P3，r1 備註）

- `static/workbench.js` 約 L665：`window.REACH?.onLang?.(...)` 訂閱語言切換，按鈕文案即時更新。
- `docs/design/smart-project-router.md` 測試表「Skill 製作階段」列改為 workbench＋註記 fix/workbench-route。

## 測試事實（修後本分支已跑）

- Python 全庫 240 tests OK（skipped=2；reach_iam_test_s2a）——含新回歸案。
- node 61/61。
- 隔離 Playwright（35352＋REACH_DATA_DIR 暫存＋e2e-isolation.json）：6/6——含「送入成功後切態」新案與
  首頁卡片→workbench、無畫布→送入對話框、有畫布→直接進 canvas、僅影片→`<video>` 封面。

## 輸出格式

- r1 兩項 P2 逐項標示「**已關閉／未關閉**」＋證據（file:line）；新發現問題（若有）列 P1-P3。
- 最後一行：`VERDICT: PASS` 或 `VERDICT: FAIL`。
