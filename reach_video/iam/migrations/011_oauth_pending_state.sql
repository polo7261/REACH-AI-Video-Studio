-- 011_oauth_pending_state.sql（M2c M2C-06）：Google OIDC state 一次性消耗。
-- google_login 存 state hash；callback 驗證後原子置 consumed_at，重放即拒。
ALTER TABLE oauth_pending ADD COLUMN IF NOT EXISTS google_state_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE oauth_pending ADD COLUMN IF NOT EXISTS google_state_consumed_at TIMESTAMPTZ;
