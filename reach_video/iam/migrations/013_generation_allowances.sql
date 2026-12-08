-- M4 預授權 P1a（M4_PREAUTH_SPEC.md §2.1）：token allowance——token 的小額試算額度。
-- 額度單位（裁決 Q1）：只按 Job 數；地端另記 GPU 秒；cost_micro 欄位本 Phase 保留但一律 0。
CREATE TABLE IF NOT EXISTS generation_allowances (
    id               BIGSERIAL PRIMARY KEY,
    token_id         BIGINT NOT NULL REFERENCES access_tokens (id) ON DELETE CASCADE,
    workspace_id     TEXT NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    kind             TEXT NOT NULL CHECK (kind IN ('image', 'video', 'audio', 'text')),
    limit_jobs       INTEGER NOT NULL DEFAULT 0 CHECK (limit_jobs >= 0),
    limit_gpu_seconds INTEGER NOT NULL DEFAULT 0 CHECK (limit_gpu_seconds >= 0),
    limit_cost_micro BIGINT NOT NULL DEFAULT 0 CHECK (limit_cost_micro >= 0),
    used_jobs        INTEGER NOT NULL DEFAULT 0,
    used_gpu_seconds INTEGER NOT NULL DEFAULT 0,
    used_cost_micro  BIGINT NOT NULL DEFAULT 0,
    expires_at       TIMESTAMPTZ,
    created_by       BIGINT REFERENCES users (id) ON DELETE SET NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS generation_allowances_token_idx ON generation_allowances (token_id);
CREATE INDEX IF NOT EXISTS generation_allowances_ws_idx ON generation_allowances (workspace_id);
