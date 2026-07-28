-- AT-006: multi-tenant paper trading (ADR-048).
-- deployments.doc is the immutable DSL snapshot at deploy time.
-- kill_switches: one row per deployment (created AT PROVISIONING so a
-- missing row for a provisioned tenant is an alarm, not "disengaged")
-- plus the platform-global row scope='platform'.
-- paper_states: one PortfolioState jsonb per deployment (Repository[T]
-- over Postgres — the Blueprint's stated SQLite→Postgres trigger,
-- "concurrent writers appear", is met by multi-tenancy day one).

CREATE TABLE IF NOT EXISTS deployments (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      uuid NOT NULL,
    strategy_id  uuid,
    name         text NOT NULL,
    doc          jsonb NOT NULL,
    status       text NOT NULL DEFAULT 'active',   -- active|stopped
    capital      numeric NOT NULL,
    last_cycled  date,
    created_at   timestamptz NOT NULL DEFAULT now(),
    stopped_at   timestamptz
);

CREATE INDEX IF NOT EXISTS deployments_user ON deployments (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS deployments_due ON deployments (status, last_cycled)
    WHERE status = 'active';

CREATE TABLE IF NOT EXISTS kill_switches (
    scope      text PRIMARY KEY,   -- 'platform' or 'deployment:<uuid>'
    engaged    boolean NOT NULL DEFAULT false,
    reason     text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO kill_switches (scope, engaged, reason)
    VALUES ('platform', false, 'provisioned')
    ON CONFLICT (scope) DO NOTHING;

CREATE TABLE IF NOT EXISTS paper_states (
    deployment_id uuid PRIMARY KEY,
    user_id       uuid NOT NULL,
    state         jsonb NOT NULL,
    updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS paper_events (
    id            bigserial PRIMARY KEY,
    deployment_id uuid NOT NULL,
    user_id       uuid NOT NULL,
    at            timestamptz NOT NULL DEFAULT now(),
    kind          text NOT NULL,   -- fill|halt|error|cycle
    detail        jsonb NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS paper_events_deployment ON paper_events (deployment_id, at DESC);
