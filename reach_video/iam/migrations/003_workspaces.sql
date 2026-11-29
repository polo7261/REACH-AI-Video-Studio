-- S2：工作區擁有權（個人隔離＋團隊工作區）。
-- 設計：docs/design/s2-workspace-ownership.md §2.1（v6，Codex r6-verify 放行）。
--
-- id 型別：workspace.id / workspace_invitations.id 皆為不透明 TEXT
-- （'w_<hex10>' 等），由伺服器端（service.ensure_personal_workspace）產生；
-- DEFAULT 僅作為直接 SQL 插入（測試／遷移腳本）時的後備產生器，
-- 呼叫端不得對其格式做 int 或其他假設。

CREATE TABLE IF NOT EXISTS workspaces (
    id          TEXT PRIMARY KEY DEFAULT 'w_' || left(md5(random()::text || clock_timestamp()::text), 10),
    type        TEXT NOT NULL CHECK (type IN ('personal', 'team')),
    name        TEXT NOT NULL,
    created_by  BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    archived_at TIMESTAMPTZ
);

-- personal：每使用者至多一個未封存個人工作區（partial unique index；
-- get-or-create 以 ON CONFLICT (created_by) WHERE ... 索引推斷，設計 §2.1 r4 P1-1 修正）。
CREATE UNIQUE INDEX IF NOT EXISTS uq_personal_per_user ON workspaces (created_by)
    WHERE type = 'personal' AND archived_at IS NULL;
CREATE INDEX IF NOT EXISTS workspaces_created_by_idx ON workspaces (created_by);

CREATE TABLE IF NOT EXISTS workspace_members (
    workspace_id TEXT NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    user_id      BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    role         TEXT NOT NULL CHECK (role IN ('owner', 'editor', 'viewer')),
    added_by     BIGINT REFERENCES users (id),
    added_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (workspace_id, user_id)
);
CREATE INDEX IF NOT EXISTS workspace_members_user_idx ON workspace_members (user_id);

CREATE TABLE IF NOT EXISTS workspace_invitations (
    id           TEXT PRIMARY KEY DEFAULT left(md5(random()::text || clock_timestamp()::text), 16),
    workspace_id TEXT NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    email        TEXT NOT NULL,
    role         TEXT NOT NULL CHECK (role IN ('editor', 'viewer')),
    token_hash   TEXT NOT NULL UNIQUE,
    invited_by   BIGINT NOT NULL REFERENCES users (id),
    expires_at   TIMESTAMPTZ NOT NULL,
    accepted_at  TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_inv_email ON workspace_invitations (email);

-- 稽核狀態機（設計 §5 audit-first）：沿用 001 的 audit_logs（action/target/detail JSONB），
-- 補 state 欄；既有列視為已完成。（已定案的實作映射：設計 §2.1 的 audit_log 對應本系統既有 audit_logs。）
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS state TEXT NOT NULL DEFAULT 'done'
    CHECK (state IN ('pending', 'done', 'failed'));
CREATE INDEX IF NOT EXISTS audit_logs_action_state_idx ON audit_logs (action, state);

-- 系統層設定（D13 稽核唯讀開關 audit_readonly_enabled 等）。
CREATE TABLE IF NOT EXISTS system_settings (
    key        TEXT PRIMARY KEY,
    value      JSONB NOT NULL DEFAULT '{}',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_by BIGINT REFERENCES users (id) ON DELETE SET NULL
);

-- D28 c：admin 重設密碼後的強制提示（登入回應帶出、ack 後清空；設計 §6）。
-- reset_notice.id 取該次 reset 的 audit_logs password_reset 記錄 id（設計 §6）。
ALTER TABLE users ADD COLUMN IF NOT EXISTS reset_notice JSONB;
