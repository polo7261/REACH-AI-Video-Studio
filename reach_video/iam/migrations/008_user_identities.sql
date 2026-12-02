-- 008_user_identities.sql（M2c M2C-04）：Google OIDC 身份綁定。
-- 以 (iss, sub) 綁定 REACH 使用者；已綁定者只以 (iss, sub) 比對，不再看 email。
CREATE TABLE IF NOT EXISTS user_identities (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    iss TEXT NOT NULL,
    sub TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (iss, sub)
);
CREATE INDEX IF NOT EXISTS idx_user_identities_user ON user_identities(user_id);
