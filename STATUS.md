# Status

**Engineering phase:** Phase 1 closed (WP-005) · **Phase 2 code-complete (WP-021)** · Phase 3 open (WP-009) · Phase 5/6 slices open (WP-012/013) · Phase 7 safety-net slice (WP-014)
**Last work package:** WP-019/020/021 — official-record corporate actions, fail-closed quality gate, bhavcopy-backed PriceProvider (2026-07-22, ADR-045)
**Business phase (EXECUTION_PLAN.md vocabulary):** Prospective Validation — paper trading, 0/13 weekly rebalances logged
**Product track (AlgoTrader, design doc F):** **Demo scope AT-000..007 COMPLETE** (2026-07-28). AT-007: dashboard — one aggregate call (totals, per-strategy value/P&L, merged human-language activity feed), post-login home, empty-state onboarding CTA. TOTP step-up moved AT-007→AT-009 (recorded: demo's only kill-switch action is ENGAGE — the fail-safe direction must not gain friction; ADR-047's protected actions are all in gated WPs). AT-006 done same day — multi-tenant paper trading: dsl_cycle (run_cycle NOT reused — ADR-048; shared session step with the backtest engine), atomic provisioning (deployment + kill-switch row + initial state), per-tenant + platform kill switches (fail-closed, absence-after-provisioning = StorageError), data-availability-triggered EOD fan-out (one tenant's failure never blocks neighbors — pinned by test), deployments/detail UI with holdings/pending/equity/activity + Stop flow, paper-trade entry from backtest results (2026-07-28). Next: AT-007 dashboard + TOTP step-up. AT-005 done same day — backtest results UI: request page (archive-floor-aware dates, capital bounds, previous runs), self-polling result page with metric tiles, single-series equity chart (theme tokens, crosshair tooltip, one axis — dataviz discipline), monthly-returns + trades tables, plain-language disclosures (data floor, survivorship, costs, no-promises); Backtest is now the strategy card's primary action (2026-07-28). Next: AT-006 multi-tenant paper. AT-003 done same day — backtest engine + jobs: deterministic EOD engine composing quantos_core accounting/costs with the DSL evaluator (new algotrader-owned target-exit transition; weekly/daily schedule semantics per G-doc §4), backtests table doubling as the SKIP LOCKED job queue, worker with injected price loader (production = BhavcopyPriceProvider + PIT NIFTY500; non-NIFTY500 fails closed), immutable DSL snapshot per run, bhavcopy archive backfilled to 2024-07-01 (~496 sessions) (2026-07-28). Next: AT-005 results UI. AT-004 done same day — no-code strategy builder: tenant-scoped strategies CRUD (jsonb, DSL-validated server-side, cross-tenant = 404, audit events) + builder UI (plain-language rule rows with indicator blurbs, clamped inputs that cannot produce a server 422, live single-name-cap check, list/empty/delete-confirm/error/offline states) — reviewed from 5 personas, 15 findings, 14 fixed, 1 recorded limitation (display name not clearable; backend contract) (2026-07-28). Next: AT-003 backtest engine + jobs + bhavcopy backfill. AT-002 done same day — Strategy DSL v1 (ADR-049): 6 close-only indicators with hand-computed pinned tests, fail-closed pydantic schema (the user-input security boundary, incl. the ADR-048 single-name cap), holdings-aware deterministic evaluator emitting quantos_core TargetWeights, normative semantics doc `docs/algotrader_venture/G-dsl-semantics-v1.md` (2026-07-28). Next: AT-004 builder UI (parallel-start rule) then AT-003 backtest engine. AT-001 done same day — Supabase-OTP auth: JWT-verified tenant-scoped API (`/api/me`), Postgres profiles + append-only audit log (idempotent SQL migrations, pg-marked tests + CI service container), login/account pages with full state handling (2026-07-28). AT-000 done same day (ADR-046..051, boundary-gated skeleton, CI, compose). Demo scope AT-000..007; AT-008..010 excluded. **Operator action open:** create the Supabase project (Mumbai) + set NEXT_PUBLIC_SUPABASE_URL / NEXT_PUBLIC_SUPABASE_ANON_KEY / ALGOTRADER_SUPABASE_URL / ALGOTRADER_SUPABASE_JWT_SECRET — live SMS login is untestable until then (everything else verified with locally-signed tokens). TOTP step-up moved to AT-007 (first real protected action = kill-switch release; recorded in the AT-001 plan).

## What's done

- Phase 0: characterization tests, golden files, determinism proof, dependency
  lock, CI, repo standards — zero behavioral change to the six original
  scripts (`momentum_backtest.py`, `paper_trader.py`, `transaction_costs.py`,
  `fetch_universe.py`, `download_data.py`, `factor_attribution.py`).
- WP-000: `docs/` hierarchy reorganized, `quantos_core/` package skeleton,
  Technical Debt Register and Risk Register stood up.
- WP-001–005 (Phase 1, closed): strict typing gate, typed immutable AppConfig,
  `Repository[T]` + transactional SQLite, JSON-lines structured logging,
  enforced import-boundary matrix (ADR-032).
- WP-007 (Phase 2, opened): DataProvider ports, PIT universe store,
  fail-closed CSV price provider (ADR-033).
- WP-008 + review hardening: broker ports, Paper/Zerodha/Angel adapters,
  persisted kill switch, gated ExecutionEngine + order journal (ADR-034);
  UNKNOWN-state error taxonomy, fail-closed price paths.
- WP-009 (Phase 3, opened): Momentum v1.0 behind the Strategy port,
  byte-equal parity with the frozen script, params in
  `strategies_registry/momentum_v1.yaml` (ADR-015).
- WP-010: static read-only operator console + kill-switch CLI (ADR-035).
- Ops: unattended daily runner + Windows scheduled task, weekdays 15:40
  (`tools/daily_run.ps1`).
- WP-011: QuantOS Desktop — local FastAPI on 127.0.0.1:8742 + Edge app
  window; broker connect flows, dashboard, kill-switch UI (ADR-036).

- WP-012 (2026-07-15, ADR-037): portfolio accounting core — immutable
  `PortfolioState`, pure T+1 fill/queue transitions with the audit
  invariants as spec, shared CostModel port (rates bit-identical to the
  frozen cost script).
- WP-013 (2026-07-15, ADR-038): `paper.run_cycle(as_of) -> CycleReport`
  over injected snapshots + the shadow harness
  (`tools/run_paper_cycle.py`, daily via `daily_run.ps1`) comparing the
  new cycle's books to `data/paper_state.json` every day.
- WP-014 (2026-07-21, ADR-039): operational safety net — webhook alert
  on any non-clean daily run (`QUANTOS_ALERT_URL`), dated daily state
  backups with 30-day rotation (`QUANTOS_BACKUP_DIR`, default
  `D:\QuantOS_Backups`), and a "QuantOS Daily Watchdog" scheduled task
  (weekdays 16:30) that alerts when the daily run never started.
  Institutional due-diligence report filed
  (`docs/01_audits/`, 2026-07-21); TD-017/TD-018 recorded.
- WP-015 (2026-07-21, ADR-040): live paper state untracked + gitignored
  (TD-016 closed) — backups are the history; clean working tree between
  runs. 2026-07-17 PIT universe snapshot committed as evidence.
- WP-016 (2026-07-21, ADR-041): Phase 4 slice — PositionLimitGate
  (single name ≤ 15% NAV, SELLs exempt, fail-closed) + CompositeGate;
  demo drills an oversized order to BLOCKED; 16 new tests (249 total).
- WP-017 (2026-07-21, ADR-042): daily paper-equity history — every
  completed run appends `date,total_value,cash,positions,degraded` to
  `data/paper_equity_history.csv` (true append, last-write-wins on
  `--force` reruns); `tools/paper_metrics.py` computes total return,
  annualized Sharpe and max drawdown from it, making the Sept-9 gate's
  "paper Sharpe > 1.0" computable. 10 new tests (259 total).
- Maintenance 2026-07-21: TD-015 closed (venv rebuilt from lockfile,
  ~205→56 packages); ADR-043 amends ADR-022/023 (metrics by cited
  ported formula, MLflow rejected); TD-012 closed (per-file inventory
  classification, Platform Code bucket).
- WP-018 (2026-07-21, ADR-044, operator-approved): bhavcopy-primary
  data architecture — `quantos_core/data/bhavcopy.py` (UDiFF parser,
  fail-closed on format change/mixed dates/dup symbols/bad closes,
  golden-pinned to the real published file) + `fetch_bhavcopy_zip`
  thin shell; `quantos_core/utils/trading_calendar.py` over
  exchange-calendars XBOM; `tools/fetch_bhavcopy.py` immutable raw
  archive under `data/bhavcopy/` (live-verified: 2026-07-21 session,
  2,685 equity rows). yfinance demoted to quarantined cross-check for
  all new code; frozen daily loop untouched until cutover. 20 new
  tests (282 total); lockfile extended by canonical-venv freeze.
- WP-019/020/021 (2026-07-22, ADR-045): Phase 2 completed —
  corporate-action adjustment from NSE's official Bc records (PR
  bundle, same cookie-free host; BONUS/FVSPLT/FVCONS computed exactly,
  rights/demergers halt by design), fail-closed `validate_close_frame`
  quality gate (calendar coverage, dense positive closes, ±35% band),
  and `BhavcopyPriceProvider` serving adjusted validated closes from
  the raw archives behind the frozen port. Archives backfilled
  2025-06-02 → 2026-07-21 (280 sessions, bhavcopy + PR, ~200 MB,
  gitignored, regenerable) and live-verified across HDFCBANK's
  2025-08-26 1:1 bonus. ADR-045 records the disproven
  UDiFF-prev-close hypothesis. 51 new tests (333 total).

## In progress / next

- Prospective validation: accumulate 13 clean weekly rebalances
  (gate review 2026-09-09). `paper_trader.py` remains the system of
  record; cutover to `paper.run_cycle` after two consecutive clean
  weekly rebalances match in shadow (first candidate: 2026-07-17).
- WP-006 (layered configuration) — reserved, not built.
- Phase 6 after cutover: engine-mediated paper fills, write-ahead
  journaling (TD-013a), reconciliation.

## Tracking

- Per-work-package reports: `docs/00_governance/Program Status Reports/`
- Open risks: `docs/00_governance/Risk Register.md`
- Known debt: `docs/00_governance/Technical Debt Register.md`
- ADRs: `docs/adr/` (031+) and Constitution Part VI (001–030)
