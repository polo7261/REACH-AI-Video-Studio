-- 010_oauth_pending_user.sql（M2c M2C-05）：consent pending 綁 user，改密碼／reset 時失效。
-- 僅 consent-flow pending 有 user_id；匿名 Google 登入 pending（user_id NULL）不綁。
ALTER TABLE oauth_pending ADD COLUMN IF NOT EXISTS user_id BIGINT REFERENCES users(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS idx_oauth_pending_user ON oauth_pending(user_id);
