-- 004_tokens.sql（M2-1）：PAT 存取憑證表（MCP_SERVER.md §4.2）。
-- 只新增表；OAuth 相關表（refresh_tokens／oauth_clients／oauth_codes）留 M2c。
-- kind 本版僅 'pat'；DB 只存 SHA-256（service 層負責），明文永不落庫。
CREATE TABLE IF NOT EXISTS access_tokens (
    id BIGSERIAL PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL DEFAULT 'pat' CHECK (kind IN ('pat')),
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL DEFAULT '',
    audience TEXT NOT NULL DEFAULT '',
    scopes TEXT[] NOT NULL DEFAULT '{}',
    workspace_ids TEXT[],
    expires_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_access_tokens_user ON access_tokens(user_id);
