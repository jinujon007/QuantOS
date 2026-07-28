---
type: project
date: 2026-07-28
area: self
project: AlgoTrader
status: active
sub_project: A — Regulatory + entity path
---

# How To Legally Sell Algo Trading In India — The Simple Guide

**What this document is:** A plain-language map of the rules for selling an
algo-trading product (like StrykeX) to other people in India, and the exact
steps to get permission. Written so anyone can follow it. Covers all 3 ways
to do it.

**Decision already made:** We start with **Option 1 (white-box builder)** —
the lightest, fastest-to-legal path. The other two options are here so you
know the full map and can upgrade later.

---

## 1. The one big idea (read this first)

Think of the stock market like a **giant bank vault**. You are NOT allowed to
walk up to the vault yourself. Only **brokers** (like Zerodha, Dhan, Angel)
have the key.

So your product can never touch the market directly. It must go **through a
broker**. The broker is the boss. The broker is responsible for every trade
your software sends. This is the rule that shapes *everything* else.

**You = the helper. The broker = the boss with the key.**

---

## 2. The rule that decides your whole path: White box vs Black box

The government (SEBI) splits all trading algos into two boxes:

| | 🟢 White box | 🔴 Black box |
|---|---|---|
| **What it means** | The user can SEE how the strategy works. Best case: **the user builds it themselves.** | The strategy is a secret recipe YOU give them. They can't see inside. |
| **Example** | Your no-code builder — the customer makes their own robot | StrykeX's "ready-made featured algos" |
| **Do you need a special licence (RA)?** | ❌ No | ✅ Yes — SEBI Research Analyst licence |
| **Approve every algo with the exchange?** | Only if the user trades super-fast (10 orders/sec+) | ✅ Yes, every single one |

👉 **This is why we chose Option 1.** If customers build their own strategies
(white box), you skip the hardest licence. The moment you sell your *own*
secret ready-made algos, you turn red and need the full licence.

---

## 3. Things EVERY option needs (no matter what)

Even the lightest path needs these. Think of them as the "safety rules for the
playground":

1. **A broker partner.** You must team up with a real broker so trades can go
   through their key. They will check you out first (due diligence).
2. **Indian computers (servers).** Your software must run on servers located
   in India. Not America, not anywhere else.
3. **A security badge (ISO 27001:2022).** A certificate that says "our
   software is safe and locked down."
4. **Security check-ups (VAPT).** Twice a year, a government-approved expert
   (CERT-In) tests your software for holes and writes a report.
5. **Safe logins.** Users log in with OAuth + a second code (2FA), and your
   system uses a fixed internet address (static IP).
6. **Keep records for 5 years.** Every action gets logged and stored.

> ⚠️ **The tricky question a lawyer must answer:** Even for a white-box
> builder, it is NOT 100% clear if your *platform* also needs to "empanel"
> (register) with the exchange, or if only the broker does. The rules are new
> and still being clarified. **Before spending big money, pay a SEBI-
> specialist lawyer for one hour to confirm this.** This is the single most
> important check.

---

## 4. The 3 doors (options) — pick your path

### 🟢 Option 1 — White-box builder ONLY  *(← we chose this)*

**Idea:** You give people tools to build their OWN trading robots. You don't
sell secret strategies. You're a workshop, not a recipe seller.

**What you need:**
- [ ] A company (private limited or LLP) — you're selling software
- [ ] A broker partner (e.g. Dhan) who lets your users connect
- [ ] Indian servers + ISO 27001 + VAPT + safe logins (Section 3)
- [ ] A lawyer's yes on the "does my platform need to empanel?" question
- [ ] **No RA licence needed** ✅
- [ ] **No per-algo exchange approval** (as long as users stay under 10 orders/sec)

**Steps in order:**
1. Register a company (a CA/CS does this in ~2–3 weeks).
2. Book a 1-hour SEBI-specialist lawyer call → confirm the white-box grey area.
3. Approach 1–2 brokers, ask for their algo-provider / API partnership program.
4. Build the product on Indian servers (AWS Mumbai, etc.).
5. Get ISO 27001 + first VAPT report before going live.
6. Launch. Users build + deploy their own strategies through the broker.

**Best for:** Starting now, small money, moving fast, staying legal.

---

### 🟡 Option 3 — Partner with someone who already has the licence

**Idea:** Someone else already has the RA licence and exchange registration.
You build the pretty product and bring the customers. They "cover" you legally.
You split the money.

**What you need:**
- [ ] Find a registered SEBI RA or an already-empanelled algo provider
- [ ] A written revenue-share agreement (a lawyer writes this)
- [ ] Your own company + product + the Section 3 safety rules still apply
- [ ] **You can sell ready-made (black-box) algos day one** because the
      partner's licence covers them

**Steps in order:**
1. Register a company.
2. Make a list of existing RAs / empanelled providers open to partnering.
3. Pitch them: "I bring the tech + customers, you bring the licence, we split."
4. Sign a clear legal agreement (lawyer-made).
5. Build product; go live under the partnership.

**Best for:** Wanting to sell ready-made algos fast WITHOUT getting your own
licence. Risk: you depend on the partner, and share profits forever.

---

### 🔴 Option 2 — Get the FULL licence yourself (the StrykeX way)

**Idea:** You become the fully licensed company. You can sell secret ready-made
algos, own everything, share profit with no one. This is what Stockwiz/StrykeX
did — over years, with money and a team.

**What you need — the RA licence:**

*If registering as YOU (an individual):*
- [ ] A **postgraduate degree** (any subject — MBA, M.Com, MA, MSc all count,
      after the 2025 rule change), **OR** a graduate degree + 5 years of
      finance-industry work experience
- [ ] Pass the **NISM Series-XV exam** (fee ~₹1,500)
- [ ] **₹1 lakh** kept aside as a fixed deposit (FD lien)
- [ ] SEBI registration fee **₹15,000** + GST

*If registering as a COMPANY (needed to grow big):*
- [ ] SEBI registration fee **₹5,50,000** + GST
- [ ] **₹25 lakh** net worth
- [ ] A qualified compliance officer + a research analyst on staff

**Plus the exchange side (for the algos):**
- [ ] Empanel with the exchange (NSE/BSE) — about **30 working days**
- [ ] Register your product — about **10 working days**
- [ ] Register EACH strategy — about **7 working days** each; every algo gets a
      unique Algo-ID
- [ ] All the Section 3 safety rules

**Steps in order:**
1. Confirm you meet the education rule (PG degree? → yes, you qualify).
2. Study + pass NISM Series-XV.
3. Set aside the FD (₹1L individual / ₹25L company).
4. Apply to SEBI for the RA licence.
5. Once licensed → apply to the exchange to empanel as an algo provider.
6. Register your product, then each algo, get Algo-IDs.
7. Partner with a broker + build the compliant product.
8. Launch.

**Best for:** The long game — full ownership, biggest business. Slowest and
most expensive to start.

---

## 5. Money + time at a glance

| | 🟢 Option 1 | 🟡 Option 3 | 🔴 Option 2 |
|---|---|---|---|
| RA licence needed? | No | Partner has it | Yes |
| Rough licence cost | ₹0 (RA) | Revenue share | ₹15k–₹5.5L + FD |
| Sell ready-made algos? | No (build-your-own only) | Yes | Yes |
| Time to legal-to-launch | Fastest | Fast | Slowest (months+) |
| Ongoing cost | Servers, ISO, VAPT | Above + profit share | Above + compliance staff |
| Biggest risk | Grey area on empanelment | Depends on partner | Cost + time before any revenue |

*Note: server + ISO + VAPT costs apply to ALL three — that's the price of
being legal at all.*

---

## 6. What to do next (Option 1 path)

1. **This week:** Book a 1-hour call with a SEBI-specialist securities lawyer.
   One question above all: *"For a white-box no-code builder where users deploy
   their own strategies through their own broker, does my platform need
   exchange empanelment, or only the broker?"*
2. **Same call:** Ask which brokers currently run open algo-provider / API
   partnership programs for a startup like this.
3. **After the lawyer's yes:** register the company and approach brokers.
4. Then we move to **Sub-project B (finding your first 10 paying customers)** —
   which we can start *in parallel*, because it doesn't need the licence.

---

## 7. Honest warnings (the forensic bit)

- These rules went live **1 October 2025** and are still being clarified.
  Treat every number here as "check before you rely on it."
- The white-box platform empanelment question is a **real unknown**. Do not
  build for months before a lawyer confirms it.
- QuantOS (your private engine's real strategies) are **black-box**. You cannot
  legally sell them to others until you're RA-registered (Option 2) or
  partnered (Option 3). So QuantOS stays a **Phase 2** asset, not the MVP.
- Being "SEBI registered" is a *permission*, not a promise your product makes
  money. StrykeX's "25,000 users / ₹100 Cr turnover" claims are unaudited
  marketing — don't copy the claims, copy the compliance.

---

## Sources

- [SEBI algo trading rules 2025–2026 — AlgoBulls](https://algobulls.com/blog/industry-insights-and-updates/sebi-new-algotrading-regulations-for-retail-investors-2026)
- [NSE implementation standards for retail algo — FinSec Law](https://www.finseclaw.com/article/nse-releases-implementation-standards-for-retail-participation-in-algorithmic-trading)
- [SEBI guidelines on retail algo participation — FinSec Tracker](https://www.finseclaw.com/article/finsec-tracker-on-sebi-issues-guidelines-on-retail-participation-in-algorithmic-trading)
- [NSE Retail Algo FAQ (PDF, 03 Nov 2025)](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/FAQ_Retail%20Algo_03112025_NSE.pdf)
- [SEBI Research Analyst registration requirements — NISM](https://www.nism.ac.in/blog/prerequisites-for-becoming-a-sebi-registered-research-analyst)
- [SEBI Research Analysts (Second Amendment) Regulations 2025 — ZFunds](https://zfunds.in/m/sebi-research-analysts-regulations)
- [Algorithmic trading in India 2026 framework — QuantInsti](https://www.quantinsti.com/articles/algorithmic-trading-india/)

*Last confirmed: 2026-07-28. Verify all fees, thresholds and the empanelment
question with a SEBI-specialist lawyer before committing money.*
