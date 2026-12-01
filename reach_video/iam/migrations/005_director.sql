-- M1：Director 追加型／稽核類資料（PostgreSQL）。只新增表，不改既有表。
-- 設計：DIRECTOR_PROJECT_ISOLATION.md §3、PRODUCTION_PACKAGE.md §6.1。

-- §6.1 冪等紀錄：唯一鍵 (principal, operation, idempotency_key)；request_sha256 不在唯一鍵內。
CREATE TABLE IF NOT EXISTS idempotency_keys (
    id              BIGSERIAL PRIMARY KEY,
    principal       TEXT NOT NULL,           -- user:<id> | token:<id>
    operation       TEXT NOT NULL,           -- director.import_package 等
    idempotency_key TEXT NOT NULL,
    request_sha256  TEXT NOT NULL,
    state           TEXT NOT NULL DEFAULT 'pending'
                    CHECK (state IN ('pending', 'done', 'failed')),
    reserved_ids    JSONB NOT NULL DEFAULT '{}',   -- 搶佔時固定的 project_id / import_id
    result_ref      JSONB,
    expires_at      TIMESTAMPTZ NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_idempotency UNIQUE (principal, operation, idempotency_key)
);

-- ImportRecord（import receipt 的 PG 鏡像，供查詢與保留政策）。
CREATE TABLE IF NOT EXISTS import_records (
    id                  BIGSERIAL PRIMARY KEY,
    import_id           TEXT NOT NULL UNIQUE,
    director_project_id TEXT NOT NULL,
    principal           TEXT NOT NULL,
    operation           TEXT NOT NULL,
    idempotency_key     TEXT,
    package_id          TEXT,
    content_sha256      TEXT,
    request_sha256      TEXT,
    revision_after      INTEGER,
    created_count       INTEGER NOT NULL DEFAULT 0,
    updated_count       INTEGER NOT NULL DEFAULT 0,
    deleted_count       INTEGER NOT NULL DEFAULT 0,
    warnings            JSONB NOT NULL DEFAULT '[]',
    media               JSONB NOT NULL DEFAULT '[]',
    id_map              JSONB NOT NULL DEFAULT '{}',
    created_by          BIGINT REFERENCES users (id) ON DELETE SET NULL,
    committed_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS import_records_project_idx ON import_records (director_project_id);

-- AgentRun：一次 Agent 工作階段（DIRECTOR_PROJECT_ISOLATION.md §3）。
CREATE TABLE IF NOT EXISTS agent_runs (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             BIGINT REFERENCES users (id) ON DELETE SET NULL,
    token_id            TEXT,
    client_id           TEXT,
    director_project_id TEXT,
    started_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at            TIMESTAMPTZ,
    summary             JSONB
);
CREATE INDEX IF NOT EXISTS agent_runs_project_idx ON agent_runs (director_project_id);
CREATE INDEX IF NOT EXISTS agent_runs_user_idx ON agent_runs (user_id);

-- ToolCall：不存參數全文（來源可能是機密會議紀錄）。
CREATE TABLE IF NOT EXISTS tool_calls (
    id            BIGSERIAL PRIMARY KEY,
    agent_run_id  BIGINT REFERENCES agent_runs (id) ON DELETE SET NULL,
    tool          TEXT NOT NULL,
    scope         TEXT,
    args_sha256   TEXT,
    args_size     INTEGER,
    result_status TEXT,
    error_code    TEXT,
    side_effect   TEXT,
    job_ids       JSONB,
    duration_ms   INTEGER,
    at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tool_calls_run_idx ON tool_calls (agent_run_id);

-- ExportRecord（NLE 匯出）。
CREATE TABLE IF NOT EXISTS export_records (
    id                 BIGSERIAL PRIMARY KEY,
    director_project_id TEXT,
    timeline_id        TEXT,
    timeline_revision  INTEGER,
    target             TEXT,
    format_version     TEXT,
    package_sha256     TEXT,
    status             TEXT,
    report             JSONB,
    created_by         BIGINT REFERENCES users (id) ON DELETE SET NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS export_records_project_idx ON export_records (director_project_id);
