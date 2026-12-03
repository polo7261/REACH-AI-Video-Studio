# Topdown Blocking 0.2.1
俯視圖調度 Skill：`SKILL.md`＋頂層參考 md（workflow／quality-control／color-legend／prompt-templates／model-capabilities／integration，原 references/ 已頂層化）給 AI agent 讀；`scripts/blocking.py` 是本機命令列工具（驗證計畫、出圖、產生影片提示詞），不呼叫任何模型 API。

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/blocking.py validate examples/plan.json
python scripts/blocking.py describe examples/plan.json      # 只看走位敘事
python scripts/blocking.py crop grid.png topdown.png
python scripts/blocking.py render examples/plan.json topdown.png output/
```

`render` 產出：`clean.png`（乾淨底圖）、`positions／trajectory／camera` 的 PNG 與 SVG、`video-prompt-A.txt`、`video-prompt-B.txt`、`waypoints.md`、`plan.json`。

範例座標為虛構示範，不能直接套到任意底圖。先查 `model-capabilities.md` 決定用 A 或 B 模式的提示詞。整合與限制見 `integration.md`。變更紀錄見 `CHANGELOG.md`。
