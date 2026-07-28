-- AT-004: per-tenant strategy documents (DSL v1 jsonb).
-- Tenant scoping is enforced in every query (user_id from verified JWT,
-- ADR-047); this table never serves a query without it.

CREATE TABLE IF NOT EXISTS strategies (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid NOT NULL,
    name       text NOT NULL,
    doc        jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS strategies_user ON strategies (user_id, updated_at DESC);
