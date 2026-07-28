---
type: project
date: 2026-07-28
area: self
project: AlgoTrader
status: active
sub_project: E — Billing + web app shell
---

# The Website, Logins, And Payments (The Shell Around Everything)

**What this is:** The parts a customer actually sees and touches — the website,
signing up, and paying. In simple words, then the tech.

**Rule of this doc:** buy/rent as much as possible, build as little as possible.
None of this is your special sauce. Use ready-made tools so you can spend your
real effort on the builder (doc C) and the engine (doc D).

---

## 1. The three pieces

1. **Logins (auth):** how people sign up and sign in.
2. **The website (app shell):** the pages — dashboard, builder, account.
3. **Payments (billing):** how they pay you every month.

---

## 2. Logins — don't build this yourself

- Use a ready-made auth service. **Firebase Auth** or **Supabase Auth**.
  (StrykeX uses Firebase — you saw it in their code.)
- Method: **mobile number + OTP** (Indians expect this), plus email/password.
- The legal rules from doc A apply: OAuth + 2FA + safe sessions. The managed
  service gives you most of this out of the box.

Why not build it: login/security is easy to get wrong and dangerous when wrong.
Rent it.

---

## 3. The website — one app, kept simple

- **One React web app** (StrykeX is exactly this — a single React app talking to
  back-end services). Mobile-friendly, no separate mobile app for the MVP.
- Pages needed for the MVP (matches doc C's 7-step journey):
  1. Sign up / log in
  2. Dashboard (my deployments, my money, kill switch)
  3. Strategy builder (the important one)
  4. Backtest results view
  5. Connect-broker screen
  6. Account + subscription page
- Host on an **Indian server region** (legal — doc A). e.g. cloud in Mumbai.

Keep the design clean and calm. This is money software — trust matters more than
flashy. (Your vault has design skills/ tools if needed.)

---

## 4. Payments — use Razorpay

- **Razorpay** is the standard for India: UPI, cards, net-banking, **UPI EMI**,
  card EMI — the same options StrykeX advertises.
- Use **Razorpay Subscriptions** for the monthly plan. Don't hand-build recurring
  billing.
- The money line (from doc B): **free tier** (build + backtest + paper) needs no
  card; **paid tier** (connect broker + live deploy) is the subscription.
- Handle: start, renew, fail, cancel, refund. Razorpay does the heavy lifting;
  you handle "is this user paid? → allow live deploy or not."

---

## 5. How it connects to the rest

```
 Customer's browser
        │
   [ React web app ]  ← auth via Firebase/Supabase
        │
        ├─ Builder + backtest  → talks to QuantOS engine (doc D)
        ├─ Deploy live         → checks "is user paid?" (Razorpay) → engine (doc D)
        └─ Account/pay          → Razorpay Subscriptions
```

The web shell (E) is the face. The engine (D) is the muscle. Auth + payments are
rented. Your build effort concentrates on the builder (C) and the engine (D).

---

## 6. Honest warnings

- **"Is this user allowed to trade live?"** is a security check, not a UI detail.
  A bug here = someone trades without paying, or worse, a paid user blocked mid-
  trade. Get the paid-status gate right and test it.
- Don't over-design the website before the builder and engine work. A beautiful
  shell around nothing sells nothing.
- Keep secrets (Razorpay keys, Firebase config, broker keys) server-side and
  encrypted. Never in the front-end code. (StrykeX leaked *dev* endpoints in
  their front-end bundle — don't copy that mistake.)

---

## What to do next

1. This becomes a code spec + plan, built alongside doc D.
2. Recommended build order inside E: auth first → account/paywall → dashboard →
   builder UI (the big one) → payments.

*Depends on:* doc C (the journey + features) and doc D (the engine it calls).
