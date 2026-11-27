# Auth 驗收測試（Phase 1）
```bash
docker exec reach-iam-postgres psql -U reach -d reach_iam -c "CREATE DATABASE reach_iam_test"
TEST_DATABASE_URL=postgresql://reach:<pw>@127.0.0.1:55440/reach_iam_test python3 -W error -m unittest tests.test_iam
```
涵蓋：default-deny、503 不開放、dev 匿名條件、Bootstrap 單次、Cookie 旗標、錯誤訊息一致、鎖定、IP 限流、token 雜湊儲存、登出撤銷、CSRF、停用即時失效、member 不可進管理/供應商、key_mask 移除、角色升降權限、邀請單次/過期、重設撤銷 Session、改密碼保留當前 Session、稽核無敏感資料。、同一使用者其餘 reset token 於改密碼後失效、自助註冊（預設關閉、pending 不可登入、核准後可登入、重複 Email 不洩漏且不覆蓋密碼、每 IP 限流、待核准上限、弱密碼／錯誤 Email 拒絕、pending 不可用 reset 繞過核准）。
