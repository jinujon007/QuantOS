---
type: adr
number: 050
date: 2026-07-28
status: proposed  # activates at AT-009; filed now so the architecture it constrains is designed against it
supersedes: none  # narrows ADR-036's secrets precedent for the product only; QuantOS operator tooling keeps it
---

# ADR-050 — Customer Broker-Credential Custody

## Status

Proposed (2026-07-28) — activates at AT-009; filed now so the
architecture it constrains is designed against it.

## Scope (F §3.2, copied)

> Customer broker-credential custody: **cloud KMS (AWS KMS Mumbai)
> from day one** — envelope encryption; decrypt permission restricted
> to a dedicated worker identity with no public-API exposure; key
> rotation procedure; ingestion path (TLS termination point, immediate
> encryption, plaintext lifetime in memory only); broker session
> lifecycle (Dhan token validity per partner call; expired session at
> order time = fail-closed skip + notify; daily re-auth UX if Dhan
> requires it; TOTP-seed custody explicitly OUT of scope v1)

## Decision

1. **Envelope encryption backed by AWS KMS, Mumbai region
   (ap-south-1), from day one.** No interim libsodium-only phase — a
   key stored on the same VPS as the ciphertext is co-located
   compromise, and "migrate to KMS later" means migrating live
   customer secrets under load. libsodium (ADR-051) is the local
   cipher under the envelope, never the root of trust. Per-credential
   data key via `GenerateDataKey`; ciphertext + wrapped data key in
   Postgres; the customer-master key never leaves KMS.
2. **Decrypt is a dedicated worker identity's permission, with no
   public-API exposure.** Only the live-worker IAM identity holds
   `kms:Decrypt`. The API service holds `kms:GenerateDataKey` /
   `kms:Encrypt` only — it can accept and encrypt credentials, never
   read them back. No route, admin tool, or support path returns
   decrypted credentials. IAM credentials reach the worker via the
   host secret store / env injection (F §3.9), never git or images.
3. **Plaintext exists only in worker memory at order time.** Never
   logged, never sent to the frontend, never in Sentry/error reports
   (PII scrubbing per F §3.9 plus an explicit credential-field
   denylist in the scrubber); dropped as soon as the broker session is
   established.
4. **Key rotation procedure documented.** AWS automatic annual CMK
   rotation on; old ciphertexts stay decryptable (KMS retains backing
   keys). Compromise runbook: revoke the worker identity's grant
   (kills all decryption immediately = platform-wide live halt, which
   is the correct fail-closed effect), issue a new CMK, force
   customers through credential re-entry — no bulk plaintext export
   step exists by construction.
5. **Ingestion path.** TLS terminates at the FastAPI service on the
   Mumbai VPS (no third-party edge in front of credential routes).
   Credential fields are encrypted in the request handler immediately
   on receipt; plaintext lifetime is bounded by that single request
   scope. Request bodies on these routes are never logged; the audit
   log records the event, never the payload.
6. **Broker session lifecycle.** Dhan's token validity model (daily
   expiry? refresh?) is confirmed on the partner call **before
   AT-009**; the confirmed model is recorded as an addendum here.
   Expired/invalid session at order time = **fail-closed skip** of
   that tenant's orders + in-app notification — never a silent retry,
   never automated re-login with stored interactive factors. If Dhan
   requires daily re-auth, the product ships a daily re-auth UX
   (prompt before market open, deployment paused until done).
   **TOTP-seed custody is explicitly OUT of scope v1** — holding a
   customer's second factor to log in silently is a custody class
   this ADR refuses.
7. **Product-only scope.** This ADR governs the algotrader product
   only. QuantOS operator tooling keeps ADR-036's process-memory
   model: operator secrets over loopback, in process memory, never
   persisted.

## Alternatives rejected

- **libsodium-only with a VPS-held key** — key and ciphertext on one
  host; a VPS compromise yields every customer's broker account.
- **Storing broker TOTP seeds for silent re-auth** — deferred to a
  future ADR if customer demand justifies the custody burden.
- **KMS decrypt permission on the API service** — one SSRF/RCE in the
  public surface would become credential disclosure.

## Consequences

- AWS enters the infrastructure for KMS only; keys and all customer
  data stay in-region (Mumbai), consistent with the localization
  posture in F §3.3 pending the lawyer's read.
- Live order flow gains a hard runtime dependency on KMS
  availability: KMS down = no decrypt = live halt. Fail-closed, and
  accepted.
- AT-009 cannot start until the Dhan token-model answer lands (§6).
