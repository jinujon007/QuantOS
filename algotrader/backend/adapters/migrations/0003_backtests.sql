-- AT-003: backtest requests double as the job queue (ADR-046: Postgres
-- SKIP LOCKED queue; a separate generic jobs table waits until a second
-- job kind actually exists). doc is the immutable DSL snapshot — edits
-- to the source strategy never change a finished backtest.

CREATE TABLE IF NOT EXISTS backtests (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         uuid NOT NULL,
    strategy_id     uuid,
    doc             jsonb NOT NULL,
    status          text NOT NULL DEFAULT 'queued',  -- queued|running|done|failed
    start_date      date NOT NULL,
    end_date        date NOT NULL,
    initial_capital numeric NOT NULL,
    requested_at    timestamptz NOT NULL DEFAULT now(),
    started_at      timestamptz,
    finished_at     timestamptz,
    metrics         jsonb,
    equity          jsonb,
    trades          jsonb,
    error           text
);

CREATE INDEX IF NOT EXISTS backtests_user ON backtests (user_id, requested_at DESC);
CREATE INDEX IF NOT EXISTS backtests_queue ON backtests (status, requested_at)
    WHERE status = 'queued';
