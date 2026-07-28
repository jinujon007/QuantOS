---
type: project
date: 2026-07-28
area: self
project: AlgoTrader
status: active
sub_project: Master roadmap (A–E)
---

# AlgoTrader Venture — Master Roadmap

**The vision:** Build and sell a StrykeX-style algo-trading product to Indian
retail traders. Separate from QuantOS (your private engine). QuantOS is a
*Phase 2 asset*, not the MVP.

**Reference target we're beating:** StrykeX / Stockwiz (algo.stockwiz.in) — SEBI
RA-registered, Dhan-integrated, React + microservices, ~₹50k–80k/yr subscription.
Their moat is licence + audience + broker, not code.

This is the entry point. Read the five sub-project docs in order:

| Doc | Sub-project | Type | Needs licence? |
|---|---|---|---|
| [A](A-regulatory-path.md) | Regulatory + entity path | Research/decision | — |
| [B](B-wedge-and-distribution.md) | Wedge + first 10 customers | Strategy | No |
| [C](C-mvp-product-scope.md) | MVP product scope | Design → build | No (white-box) |
| [D](D-multitenant-engine.md) | Multi-tenant engine | Design → build | No |
| [E](E-billing-and-web-shell.md) | Web app + payments | Design → build | No |

---

## The one-page truth

1. **You can start legally without a licence** by shipping a **white-box no-code
   builder** (Option 1). Users build their own strategies; you're a workshop.
2. **You cannot sell ready-made algos** (black-box) — including QuantOS's real
   strategies — until you're RA-registered or partnered. That's Phase 2.
3. **The hard parts aren't code:** the licence grey area (needs a lawyer) and the
   audience (needs building now, in parallel).
4. **Your unfair advantage:** QuantOS already gives you the data pipeline,
   backtest engine, broker adapters, risk gates, and kill switch. The MVP is
   mostly wrapping that engine for many users — not building a new one.

---

## Sequence + dependencies

```
        ┌─────────────────────────────────────────────┐
        │  RUN IN PARALLEL, STARTING NOW               │
        │                                              │
  A (lawyer call ► confirm white-box empanelment)      │
        │                                              │
  B (start Telegram + content ► build the crowd)       │
        └───────────────┬──────────────────────────────┘
                        │  (A says "legal to build")
                        ▼
        C (fix MVP scope: ~30 params, 8 indicators)
                        │
                        ▼
        D (multi-tenant PAPER engine)  ◄─ built with ─►  E (auth, shell, payments)
                        │
                        ▼
        D-live (real-money routing, only after paper is reconciled + stable)
                        │
                        ▼
        Launch Option 1 to B's first 10 customers
                        │
                        ▼
        PHASE 2: get RA licence / partner ► add prebuilt algos (incl. QuantOS)
```

**Golden rule of the sequence:** A and B start *today* and need no product. C/D/E
only start once A confirms the path. Live money only after D's paper version is
proven.

---

## Phases (plain)

- **Phase 0 — Validate (now, ~weeks):** lawyer call (A) + start the crowd (B).
  Cost: a lawyer's fee + your time. Output: "yes it's legal" + a growing Telegram.
- **Phase 1 — Build MVP (months):** C scope → D paper engine + E shell → D live.
  Cost: Indian servers, ISO 27001, VAPT, maybe a backend engineer. Output: a
  legal, sellable white-box builder.
- **Phase 2 — Upgrade (later):** RA licence or partner → sell prebuilt algos,
  bring QuantOS strategies to market, add brokers, course, community tiers.

---

## Honest cost + effort (forensic)

- **Phase 0** is cheap: a few thousand rupees + your hours. Do it regardless.
- **Phase 1** is where real money and real engineering go: compliant infra
  (servers/ISO/VAPT) has a running cost *before you earn a rupee*, and the
  multi-tenant live engine (D) is likely beyond solo — plan for help.
- **You are a non-coder.** Two realistic routes for Phase 1: (a) AI-assisted
  build with heavy discipline (you have QuantOS as proof this can work), or (b)
  a technical co-founder / hired engineer. This is the biggest open decision
  after the lawyer call.
- **Do not quit anything for this until Phase 0 says go.** The lawyer answer and
  the first 10 interviews will tell you if this is real.

---

## The four-lens check (from your vault framework)

- **Employee lens:** "Can I do this on evenings/weekends?" Phase 0 yes. Phase 1
  no — it needs real time or a partner. Decide before Phase 1.
- **Co-founder lens:** "Where's my technical other half?" You likely need one for
  D. Start looking during Phase 0.
- **Founder lens:** "What do I own that others can't copy?" Not the code — the
  *audience* (B) and eventually QuantOS's proven strategies (Phase 2). Guard both.
- **Managing-partner lens:** "Would I fund this?" Only after Phase 0 proof:
  demand + legal-yes. Until then it's an idea, not an investment.

---

## Immediate next actions

1. **Book the SEBI-specialist lawyer call** (doc A, Section 6). One question above
   all: does a white-box builder platform need exchange empanelment, or only the
   broker?
2. **Start the Telegram group + first content post** (doc B). Today. No excuses,
   no product needed.
3. **Come back to C** to fix the exact ~30 parameters + ~8 indicators — that
   becomes the first real build spec.

*The two things that decide everything — the lawyer's answer and the first 10
interviews — cost almost nothing and can both start this week.*
