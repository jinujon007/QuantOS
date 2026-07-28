-- AT-001: profiles + platform audit log (ADR-047).
-- audit_log is append-only: the production app role receives INSERT/SELECT
-- only (no UPDATE/DELETE grants) — grants are applied per-environment at
-- provisioning, not here, so local dev with a superuser still works.

CREATE TABLE IF NOT EXISTS profiles (
    user_id      uuid PRIMARY KEY,
    phone        text,
    display_name text,
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit_log (
    id      bigserial PRIMARY KEY,
    at      timestamptz NOT NULL DEFAULT now(),
    user_id uuid,
    action  text NOT NULL,
    detail  jsonb NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS audit_log_user_at ON audit_log (user_id, at);
