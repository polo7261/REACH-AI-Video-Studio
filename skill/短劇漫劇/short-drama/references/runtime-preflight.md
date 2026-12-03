# 專案定位與安全寫入

## 定位專案

優先使用使用者給出的專案路徑；沒有專案時可以直接在使用者指定目錄完成獨立任務。需要專案配置時執行：

```bash
python3 <core>/scripts/project_tool.py init <project> --title "專案名"
```

本文各處寫作 `python3`；Windows 原生環境沒有這個名字，改用 `py -3` 或 `python`。
套件指令碼（含 Dashboard）在 macOS、Linux、WSL 與 Windows 原生都可執行。

創作文件固定寫入 `劇集/<EP>/`。只讀取當前任務需要的直接輸入；不要掃描整個專案尋找可補造的上游。

## 寫入紀律

- 創作正文直接寫五份 Markdown，修改時保留未受影響內容與穩定可見 ID。
- 輸入目錄、隱藏執行目錄、製作成果和憑據不是創作正文；不要把它們複製進提示詞。
- 文字寫入使用臨時檔案加原子替換；外部編輯發生時先重新讀取，不靜默覆蓋。
- Dashboard 只展示和編輯專案檔案，不承擔創作路由或生產授權。
- 外部生產仍由 `$short-drama-produce` 預覽精確任務、取得顯式確認後執行。

輸出語言、穩定 ID 與信任邊界見 [契約與所有權](contract-and-ownership.md)。
