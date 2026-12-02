-- 006_oauth.sql（M2c）：OAuth 2.1 AS 相關表（MCP_SERVER.md §4.2）。
-- access_tokens：kind 開放 'oauth'（遠端 MCP 發放的 access token，與 PAT 同表同驗證路徑）、
-- 加 client_id（發放來源 client）。明文永不落庫，DB 只存 SHA-256。
ALTER TABLE access_tokens DROP CONSTRAINT access_tokens_kind_check;
ALTER TABLE access_tokens ADD CONSTRAINT access_tokens_kind_check CHECK (kind IN ('pat', 'oauth'));
ALTER TABLE access_tokens ADD COLUMN IF NOT EXISTS client_id TEXT;

-- refresh token：30 天、輪替；family_id 串鏈，偵測重用即整串撤銷（§4.2）。
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id BIGSERIAL PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    family_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL,
    audience TEXT NOT NULL DEFAULT '',
    scopes TEXT[] NOT NULL DEFAULT '{}',
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    replaced_by BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_refresh_tokens_family ON refresh_tokens(family_id);
CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user ON refresh_tokens(user_id);

-- 預先註冊的 client（DCR 預設關閉）；kind='cid-metadata' 為 Client ID Metadata Document
-- 的快取（client_id 本身是 https URL，向該 URL 取得 RFC 7591 風格 metadata）。
CREATE TABLE IF NOT EXISTS oauth_clients (
    client_id TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    redirect_uris TEXT[] NOT NULL DEFAULT '{}',
    scopes TEXT[] NOT NULL DEFAULT '{}',
    kind TEXT NOT NULL DEFAULT 'web' CHECK (kind IN ('web', 'cid-metadata')),
    metadata_doc JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 授權碼：短時效、單次使用（used_at）；PKCE S256 必帶。
CREATE TABLE IF NOT EXISTS oauth_codes (
    code_hash TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    redirect_uri TEXT NOT NULL,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scopes TEXT[] NOT NULL DEFAULT '{}',
    resource TEXT NOT NULL DEFAULT '',
    code_challenge TEXT NOT NULL,
    code_challenge_method TEXT NOT NULL DEFAULT 'S256',
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- /oauth/authorize 未登入時暫存原始請求（Google 登入回來後重放）。
CREATE TABLE IF NOT EXISTS oauth_pending (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    payload JSONB NOT NULL,
    google_nonce TEXT NOT NULL DEFAULT '',
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
