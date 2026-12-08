-- M4 預授權 P1a（M4_PREAUTH_SPEC.md §2.1）：generation_requests（approval_required 流程＋扣抵紀錄）
-- 與 approval_grants（使用者核准憑證，一次性）——同一流程物件，併同一 migration（規格 §2.3）。
CREATE TABLE IF NOT EXISTS generation_requests (
    id                 BIGSERIAL PRIMARY KEY,
    request_id         TEXT NOT NULL UNIQUE,
    idempotency_key    TEXT,
    principal          TEXT,
    endpoint           TEXT,
    user_id            BIGINT REFERENCES users (id),
    token_id           BIGINT REFERENCES access_tokens (id),
    -- 規格 §2.1 寫 NOT NULL；但 shadow 觀察列由出口閘門記錄（無請求上下文）可為 NULL——實作偏差見稽核報告
    workspace_id       TEXT,
    project_id         TEXT,
    director_project_id TEXT,
    job_id             TEXT,
    kind               TEXT NOT NULL CHECK (kind IN ('text', 'image', 'video', 'audio', 'compose')),
    node_kind          TEXT,
    provider           TEXT NOT NULL,
    model              TEXT NOT NULL,
    estimate           JSONB,
    authorized_by      TEXT,
    status             TEXT NOT NULL CHECK (status IN ('pending_approval', 'approved', 'debited', 'succeeded', 'failed', 'rejected', 'expired', 'cancelled')),
    error_code         TEXT,
    payload_sha256     TEXT,
    expires_at         TIMESTAMPTZ,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS generation_requests_idem_uq
    ON generation_requests (principal, endpoint, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS generation_requests_status_idx ON generation_requests (status);

-- approval_grants：使用者（僅 Cookie 請求）對單一 generation_request 的一次性核准
CREATE TABLE IF NOT EXISTS approval_grants (
    id                   BIGSERIAL PRIMARY KEY,
    approval_id          TEXT NOT NULL UNIQUE,
    generation_request_id BIGINT NOT NULL REFERENCES generation_requests (id),
    approved_by          BIGINT NOT NULL REFERENCES users (id),
    payload_sha256       TEXT NOT NULL,
    approved_value_sha256 TEXT,
    expires_at           TIMESTAMPTZ NOT NULL,
    used_at              TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS approval_grants_request_idx ON approval_grants (generation_request_id);
