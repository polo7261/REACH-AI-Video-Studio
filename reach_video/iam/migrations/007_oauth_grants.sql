-- 007_oauth_grants.sql（M2c M2C-01）：OAuth 同意紀錄。
-- 每個 (user, client) 的已同意 scope 集合 = 所有未撤銷列的 scopes 聯集；
-- 授權請求 scope 為該聯集子集才可靜默授權，否則須再次走同意頁。
CREATE TABLE IF NOT EXISTS oauth_grants (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL,
    scopes TEXT[] NOT NULL DEFAULT '{}',
    granted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_oauth_grants_user_client ON oauth_grants(user_id, client_id);
