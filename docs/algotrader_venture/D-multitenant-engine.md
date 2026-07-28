---
type: project
date: 2026-07-28
area: self
project: AlgoTrader
status: active
sub_project: D — Multi-tenant execution engine
---

# Turning QuantOS (Built For One Person) Into An Engine For Many

**What this is:** The plan to take your private QuantOS engine — which runs YOUR
one account — and turn it into an engine that safely runs strategies for many
paying customers at once. Simple words first, then the technical detail.

---

## 1. The core problem in one picture

Today: **QuantOS = one kitchen cooking one meal for you.**

Needed: **A kitchen that cooks many different meals for many customers at once,
where each customer's food never touches another's, and any one can be stopped
instantly.**

That separation — "each customer isolated and safe" — is called **multi-tenancy**.
It's the whole job of doc D.

---

## 2. What you keep vs what you build

**Keep from QuantOS (your advantage):**
- Strategy logic + indicators (the actual trading brains)
- Backtest engine + data pipeline (bhavcopy, corporate actions)
- Broker adapters (adapt for Dhan)
- Risk gates (position limits) + kill switch
- Portfolio accounting

**Build new (the multi-tenant layer around QuantOS):**
- User accounts + which strategies each user deployed
- A safe vault for each user's broker keys (encrypted)
- Separate "workers" so one user's strategy can't break another's
- Order routing per user, through their own broker
- Speed limit (stay under 10 orders/sec per user — legal rule)
- A per-user audit log kept 5 years (legal rule)
- Live-data fan-out (one market feed → many strategies)

QuantOS becomes the **library**; the new layer is the **factory** that runs many
copies of it safely.

---

## 3. How it works (the flow)

```
 Market data (one feed)
        │
        ▼
 [ Signal engine ]  ← runs each user's strategy logic, makes buy/sell signals
        │
        ▼
 [ Per-user order router ]  ← checks risk gates + speed limit, then...
        │
        ▼
 Each user's OWN broker (Dhan) API  ← broker sends order to exchange
        │
        ▼
 [ Audit log + dashboard + kill switch ]
```

Key point: **the order always goes out through the *user's own* broker account.**
You never hold their money. You never touch the exchange. (Doc A's golden rule.)

---

## 4. The safety rules baked in (non-negotiable)

1. **Isolation:** one user's crash/error must never affect another's trades.
   → separate worker processes/queues per deployment.
2. **Credential vault:** broker API keys encrypted at rest (e.g. envelope
   encryption), decrypted only in memory at order time. Never logged.
3. **Speed limit:** hard cap under 10 orders/sec per user (legal threshold).
4. **Per-user kill switch:** instantly stops one user's deployments. Reuse
   QuantOS's persisted kill switch, scoped per user.
5. **Reconciliation:** every day, check "what we think happened" vs "what the
   broker says happened." Flag mismatches. QuantOS already has a shadow-compare
   pattern to build on.
6. **Audit trail:** every signal, order, fill, error logged with user + time,
   kept 5 years (legal).
7. **Fail-closed:** if data is bad or a check fails, do nothing rather than
   trade wrong. QuantOS is already built this way — keep it.

---

## 5. Rough architecture (technical)

- **Signal service:** shared market data in → per-strategy signals out. Stateless
  where possible. (Extends QuantOS strategy layer.)
- **Execution workers:** a queue (e.g. Redis/RabbitMQ) + worker pool; each
  deployment processes its own signals → orders. Horizontal scale = add workers.
- **Broker gateway:** per-user adapter instances holding that user's session;
  wraps QuantOS broker ports; enforces rate limit + risk gates before send.
- **Credential vault:** KMS-backed encryption (cloud KMS or age/libsodium),
  keys never at rest in plaintext.
- **State store:** per-user portfolio + deployment state (Postgres). Replaces
  QuantOS's single-file SQLite for the multi-user path.
- **Data localization:** all of the above on **Indian servers** (legal — doc A).
- **Observability:** per-user logs, alerts on any non-clean run (QuantOS already
  has webhook alerts + watchdog — extend per user).

---

## 6. Why this is the biggest lift (honest)

- QuantOS is correct but **single-tenant**: one config, one SQLite file, one
  account, one operator watching. Multi-tenant means concurrency, isolation,
  encrypted secrets, per-user lifecycle, and 24/7 unattended reliability for
  *other people's money.* That's a real jump in engineering.
- This is the part you'll most likely need **help** with (a backend engineer, or
  a lot of careful AI-assisted building). Budget for it.
- Do NOT rush live money. The order in the roadmap is deliberate: paper-trading
  multi-tenant first, live only after reconciliation is rock-solid.

---

## What to do next

1. This becomes a real code spec + implementation plan (after doc C's parameter
   list is fixed).
2. First build target: multi-user **paper** trading (no real money) — proves the
   isolation + engine without the risk.
3. Live routing comes only after paper multi-tenancy is stable and reconciled.

*Depends on:* doc C (what strategies the engine must run) + doc A (legal infra
rules: Indian servers, audit, rate limits).
