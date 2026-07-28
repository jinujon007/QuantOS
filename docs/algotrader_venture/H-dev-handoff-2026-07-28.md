# H — Development Handoff (2026-07-28, revised after the audit pass)

**Purpose:** paste this into a new chat (or tell Claude "read docs/algotrader_venture/H-dev-handoff-2026-07-28.md") to continue AlgoTrader development with zero warm-up. No secrets in this file — machine-local facts live in `algotrader/infra/runbook-local.md` (gitignored).

---

## 1. What this project is

**AlgoTrader** — customer-facing SaaS where a retail trader builds a trading strategy without code, backtests it on real NSE data, paper trades it, and (later, gated) deploys it live via their own broker. Built ON **QuantOS** (this repo's engine) as a library: never fork it, and never bend engine code to suit the product. Genuine engine *defects* are fixed in the engine with their own tests (three were, see §5). Commercial plan: venture docs A–E; technical source of truth: **`docs/algotrader_venture/F-mvp-technical-design.md`** (v2). DSL semantics: **`G-dsl-semantics-v1.md`** (normative). Governance: **ADR-046..051** in `docs/adr/`.

## 2. State: demo MVP built, audited, and verified end to end

Branch **`feat/algotrader-demo-mvp`** (unmerged). AT-000..AT-007 delivered the demo; a four-agent audit plus a live walkthrough on 2026-07-28 found and fixed a substantial set of defects, including four that had made the real price path unusable.

| Commit | Delivered |
|---|---|
| d7f6dae..aac7bb4 | AT-000..AT-007 (design, auth, DSL, builder, backtest engine + queue, results UI, multi-tenant paper, dashboard) |
| d0f6c75 | Demo Freeze polish |
| 34e2a21 | ES256/JWKS token verification |
| fdb65e6 | Audit fixes: security, durability, risk cap |
| 4b3691a | Schedule causality, retry storms, Bc parse defect |
| 9ad3af5 | Unblock the production price path |
| 46cd391 | Fixes for the defects found *in* those fixes |

**Verified working end to end in the browser on real NSE data:** sign in → build strategy → backtest (2025-02-01 → 2026-07-28, 187 trades, +12.7%, Sharpe 0.54, −20.2% max drawdown) → paper trade (cycled on the 2026-07-28 close, queued 10 BUYs) → stop (kill switch engaged atomically).

**Gates:** 471 pytest (122 algotrader + 349 engine, pg suite against real Postgres), `mypy --strict` on `quantos_core` AND `algotrader`, ruff check + format, web lint + build (11 routes).

## 3. Architecture map

```
algotrader/backend/domain/     dsl.py (schema=security boundary) · dsl_eval.py · indicators.py
                               backtest.py · dsl_cycle.py · session.py · schedule.py
algotrader/backend/adapters/   db.py · backtests.py · paper.py · archive.py (what data exists,
                               which names are honestly priceable) · migrations/*.sql
algotrader/backend/app/        main.py · auth.py · deps.py (Claims/Db/uuid_or_404/capital bounds)
                               routes_{strategies,backtests,deployments,dashboard}.py
algotrader/backend/workers/    __main__.py (poll loop) · runner.py (jobs + universe selection)
                               paper_cycle.py (EOD fan-out)
algotrader/web/src/            app/** · components/builder/* · lib/{dsl,api,supabase}.ts
tests/algotrader/              pg-marked tests need ALGOTRADER_TEST_DATABASE_URL
```

Hard rules: nothing outside `algotrader/` imports it (CI-enforced); algotrader imports quantos_core public surfaces only; tenant_id only from a verified JWT; fail-closed everywhere.

## 4. How to run locally

Follow **`algotrader/infra/runbook-local.md`** (gitignored; 4 windows: Postgres → API :8000 → worker → web :4321).

**Restart the API and worker after pulling code.** Both hold Python modules in memory; a stale worker silently re-runs old logic and looks like the fix didn't work. This cost real time during the audit.

## 5. What the audit changed

**Security.** A blank `ALGOTRADER_SUPABASE_JWT_SECRET` failed *open* — `os.environ.get` returns `""` for a declared-but-empty var, the guard tested `is None`, and an empty HS256 key verifies self-signed tokens for any tenant. Backtest and paper failures stored full tracebacks and exception messages in tenant-readable fields. One tenant could flood the shared queue and silently stop every other tenant's paper cycles.

**Correctness.** The worker held one uncommitted transaction across an entire poll iteration. Equal-weight sizing put ~100% of a book into a single name when only one ticker signalled — 6× the ADR-048 cap the schema claims to guarantee. "Weekly" meant "daily" in paper trading. Orphaned jobs stayed `running` forever. RSI read 100 on a flat series.

**The real price path had never run.** Four defects stacked behind one another, each only reachable once the previous was fixed: the DSL serialized both `all` and `any` (crashing every strategy page); one NSE Bc row has an unquoted comma that made pandas reject the file, failing any window crossing 2024-08-21; the PIT universe stores yfinance-form tickers while bhavcopy uses bare symbols; and placeholder scrips plus mid-window listings have no prices at all.

**A second review pass then found five defects in those fixes** — including a calendar lookahead that raised on 2026-12-31 (the one day a weekly strategy must rebalance) and an IST-midnight SQL comparison that disabled the retry guard between 00:00 and 05:30 IST. Both were verified against the live calendar and database before fixing.

## 6. Deliberately NOT built (gated — needs operator + legal)

AT-008 billing, AT-009 Dhan broker + credential vault, AT-010 live deploy. TOTP step-up lands with AT-009. Non-NIFTY500 universes fail closed. Trailing stop / ATR / VWAP / volume / intraday = DSL v1.1+.

## 7. Open decisions for the operator

1. **A real split is missing from the corporate-actions archive.** SHRIRAMFIN split 1:5 on 2025-01-10 (close 2809.85 → 532.00), and no Bc file in the whole 512-bundle archive carries that record. The engine correctly halts rather than serve an unadjusted −81% jump, which means **any backtest window containing 2025-01-10 fails**. This is missing source data, not code. Options: fetch corporate actions from a second NSE source, or keep an operator-maintained override table. Nothing should paper over it — the band check is what caught it.
2. **Bonus DEBENTURES classification.** A bonus of NCRPS (preference shares) is now correctly treated as *not* an equity bonus. `BONUS DEBENTURES 5:1` follows the same logic but stays in the fail-closed set that ADV-1's test pins. Moving it is a risk call, not a regex call.
3. **Rotate all Supabase keys** before anyone else touches the app (they transited chat).
4. **Universe narrowing is now disclosed but silent.** A backtest excludes members that had not listed at the window start and members with an unpriceable corporate action (25 of 504 over the demo window). F §3.5 covers it as survivorship; consider a UI line.
5. Lawyer call (gates AT-009/010) — 5 questions in F §4 parallel-tracks.

## 8. Next steps

1. PR `feat/algotrader-demo-mvp` → main, merge after CI.
2. Decide item 7.1 — until then, the demo must use a window that starts after 2025-01-10.
3. Audience building per doc B (Telegram) — the demo now exists to show.
4. Real SMS provider (MSG91/Twilio) when outsiders need login.

## 9. Working agreements

Plan per work package, TDD, one reviewable commit per WP, adversarial review before finalizing designs, every WP closes with: full gates + `tools/generate_inventory.py` + STATUS.md line. Every deviation from a plan/ADR is recorded, never silent. New ADRs start at ADR-052.

**Lesson from this session:** 89 passing tests proved almost nothing about the production data path, because every test injected a synthetic price loader. All four stacked defects were invisible to that suite and only surfaced by using the product. Keep a smoke test that runs one small backtest against the real archive.
