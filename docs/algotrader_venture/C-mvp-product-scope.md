---
type: project
date: 2026-07-28
area: self
project: AlgoTrader
status: active
sub_project: C — MVP product scope
---

# The Smallest Product You Can Actually Sell (MVP)

**What this is:** The thinnest version of AlgoTrader that is (a) legal under
Option 1, (b) genuinely useful, (c) something you can build without a team.
Everything not on the "IN" list waits.

**The rule that shapes the MVP:** Option 1 = **white-box only.** Users build
their OWN strategies. You do NOT ship secret ready-made algos (that's black-box,
needs a licence). So the MVP is an empty, powerful *workshop* — not a shop of
recipes.

---

## 1. The one-sentence product

> A no-code website where a normal trader builds a trading strategy by clicking,
> tests it on past data, tries it with fake money, and — if they pay — connects
> their own broker and lets it run live.

That's it. That's the whole MVP.

---

## 2. What's IN the MVP (build these)

| # | Feature | Why it's essential |
|---|---|---|
| 1 | **Sign up / log in** (mobile OTP) | Need accounts. Keep it simple. |
| 2 | **No-code strategy builder** | The core. Start with ~20–30 parameters, NOT 500. Price, volume, a handful of indicators (moving average, RSI, breakout), entry/exit, stop-loss, target. |
| 3 | **Backtest** on past data | Uses your existing QuantOS bhavcopy data pipeline. "Would this have worked?" |
| 4 | **Paper trade** (fake money, live market) | The free hook from doc B. No risk, builds trust. |
| 5 | **Connect your own broker** (start with ONE — Dhan) | The legal way to trade. User's own account. |
| 6 | **One-click live deploy** of the user's OWN strategy | The thing people pay for. |
| 7 | **Kill switch + basic dashboard** | Safety + "what's my robot doing." Reuse QuantOS's kill switch. |
| 8 | **Subscription payment** (Razorpay) | Free tier → paid live tier. See doc E. |

That's the entire list. Eight things.

---

## 3. What's OUT (do NOT build yet)

- ❌ **Ready-made "featured" algos** — black-box, illegal without a licence
  (doc A). This is Phase 2, after you're RA-registered or partnered.
- ❌ **500 parameters / 80 indicators** — start with ~30 params, ~8 indicators.
- ❌ **Multiple brokers** — one broker (Dhan) first. Add more only when demanded.
- ❌ **Mobile app** — mobile-friendly website is enough.
- ❌ **The paid course, options wizard, "algo of the week," live TV support** —
  all StrykeX extras. None are the core. Later.
- ❌ **Commodity / every segment** — start with equity + simple options. That's it.
- ❌ **Your QuantOS strategies** — private, black-box, Phase 2 asset.

Every "no" here is a month you don't spend before earning.

---

## 4. What you already have (your unfair advantage)

You are NOT starting from zero. QuantOS gives you, for free:
- A **data pipeline** (bhavcopy, corporate actions, PIT universe) → powers backtest.
- **Broker adapters** (Zerodha/Angel/Paper) → adapt for Dhan.
- A **backtest + paper engine** → the guts of features 3 and 4.
- **Risk gates + kill switch** → features 6 and 7.
- **333 tests + discipline** → you know how to build this correctly.

The MVP is mostly **wrapping QuantOS's engine in a multi-user website**, not
inventing a new engine. That's doc D.

---

## 5. The user's journey (what a customer actually does)

1. Signs up with mobile number.
2. Builds a strategy by clicking (no code).
3. Backtests it → sees a chart + numbers.
4. Paper-trades it for a week → sees fake-money results.
5. Likes it → pays → connects their Dhan account.
6. Clicks "Deploy Live" → their robot trades their real money through their own
   broker.
7. Watches the dashboard; hits the kill switch if scared.

If a customer can do these 7 steps, you have a business.

---

## 6. Honest warnings

- The builder is the hardest part to make *simple*. Non-coders must find it easy
  or they leave. Spend your design effort here, cut it everywhere else.
- Live money = real risk. The kill switch, rate-limits (<10 orders/sec), and
  clear "your money, your risk" messaging are not optional.
- Don't let the MVP creep. Every extra feature delays your first ₹.

---

## What to do next

1. Confirm the ~30 parameters + ~8 indicators list (I can draft it).
2. That list becomes the spec for the builder.
3. Then doc D (the engine behind it) and doc E (the website + payments).

*This is the first sub-project that becomes a real code spec + implementation
plan.*
