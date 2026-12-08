-- M4 預授權 P1a（M4_PREAUTH_SPEC.md §2.1）：ProductionPlan／Director 預算。
-- 裁決 Q3：API 與核准流程延到 Director 整合；本 Phase 只建表、不開放。
CREATE TABLE IF NOT EXISTS plan_budgets (
    id                 BIGSERIAL PRIMARY KEY,
    director_project_id TEXT NOT NULL,
    plan_revision      INTEGER NOT NULL,
    workspace_id       TEXT NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    limits             JSONB NOT NULL,
    used               JSONB NOT NULL DEFAULT '{}'::jsonb,
    approved_by        BIGINT NOT NULL REFERENCES users (id),
    approved_via       TEXT NOT NULL DEFAULT 'ui' CHECK (approved_via = 'ui'),
    approved_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at         TIMESTAMPTZ,
    status             TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'exhausted', 'revoked', 'superseded')),
    revoked_at         TIMESTAMPTZ,
    revoked_by         BIGINT REFERENCES users (id)
);
-- 同一 (director_project_id, plan_revision) 只允許一筆 active（規格 §2.1）
CREATE UNIQUE INDEX IF NOT EXISTS plan_budgets_active_uq
    ON plan_budgets (director_project_id, plan_revision) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS plan_budgets_ws_idx ON plan_budgets (workspace_id);
