"""終端機核准／停用帳號（走 iam.service.update_user：同交易建立個人工作區＋寫稽核紀錄）。

用法：
  .venv/bin/python scripts/approve_users.py                 # 列出 pending 帳號
  .venv/bin/python scripts/approve_users.py approve EMAIL   # 核准
  .venv/bin/python scripts/approve_users.py disable EMAIL   # 停用／拒絕
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reach_video import config  # noqa: E402,F401  載入 .env（DATABASE_URL）
from reach_video.iam import service  # noqa: E402

users = service.list_users()
if len(sys.argv) < 3:
    pend = [u for u in users if u.get("status") == "pending"]
    print(f"pending {len(pend)} 筆：")
    for u in pend:
        print(f"  id={u['id']}  {u['email']}  {u.get('display_name') or ''}")
    sys.exit(0)

act, email = sys.argv[1], sys.argv[2].strip().lower()
target = next((u for u in users if u["email"].lower() == email), None)
owner = next((u for u in users if u.get("system_role") == "owner" and u.get("status") == "active"), None)
if not target:
    sys.exit(f"找不到帳號：{email}")
if not owner:
    sys.exit("找不到啟用中的 Owner 帳號")
status = {"approve": "active", "disable": "disabled"}.get(act)
if not status:
    sys.exit("動作只能是 approve 或 disable")
u = service.update_user(service.get_user(owner["id"]), target["id"], status, None, None, "cli")
print(f"✓ {u['email']} → {u['status']}（操作者：{owner['email']}）")
