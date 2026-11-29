#!/usr/bin/env python3
"""把 Python 載荷轉成 Colab 可貼的 b64 單行 cell（防 CodeMirror 自動縮排毀縮排）。

用法：python3 make_cell.py scripts/payloads/comfy_deploy_cell.py > /tmp/cell.txt
"""
import base64
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()
line = 'import base64;exec(base64.b64decode("' + base64.b64encode(src.encode()).decode() + '").decode())'
print(line)
