-- M3-2c：workspace 範本（AI_DIRECTOR_V3.md「存 workspace 範本重用」；MIGRATION_PLAN §2）。
-- 同一 workspace 內 (kind, name) 唯一——save 同名即更新（冪等，避免清單出現重複）。
CREATE TABLE IF NOT EXISTS workspace_templates (
    id          BIGSERIAL PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('character', 'visual_bible')),
    name        TEXT NOT NULL,
    payload     JSONB NOT NULL,
    created_by  BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_workspace_template UNIQUE (workspace_id, kind, name)
);
CREATE INDEX IF NOT EXISTS workspace_templates_ws_idx ON workspace_templates (workspace_id, kind);
