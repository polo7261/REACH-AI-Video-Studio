"""pytest 全域防線（2026-12-09 事故）：測試進程不得指向正式資料庫。

事故經過：agent 的 shell session 被 `export $(grep ^DATABASE_URL .env | xargs)` 污染，
後續 pytest 進程繼承正式 DATABASE_URL；test_m4_quota 中未 patch DATABASE_URL 的測試
經 preauth gate（shadow）把觀察列寫進正式 reach_iam。

防線：pytest 收集前檢查 os.environ["DATABASE_URL"]——有值且名稱不含 "test"
（reach_iam_test／reach_m4p_*_test／reach_iam_e2e_* 等）→ 直接 raise，拒絕執行。
未設定（單機 JSON 模式測試）不受影響；TEST_DATABASE_URL（測試自行接線用）不在此限。
"""
import os
import sys

_url = (os.environ.get("DATABASE_URL") or "").strip()
if _url and "test" not in _url.rsplit("/", 1)[-1].lower():
    sys.stderr.write(
        f"conftest: DATABASE_URL 指向疑似正式資料庫（{_url.rsplit('/', 1)[-1]}）——"
        "測試拒絕執行（2026-12-09 正式站污染事故防線）。"
        "測試請用 TEST_DATABASE_URL 或在測試內 patch。")
    sys.exit(2)
