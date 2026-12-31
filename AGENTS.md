# AGENTS.md — Stock Trends API

## Purpose

This repository powers the Stock Trends API and agent monetization system.

Primary goals:

* maintain a stable FastAPI production service
* support multiple payment rails for API access
* ensure accurate request logging and metering
* enable agent-native monetization (per-request and session payments)
* preserve backward compatibility for developers
* support future token-based incentives (STOK)
* align implementation with /docs strategy and architecture

---

## Core Principles

1. **Production stability first**
2. **Payment correctness is critical**
3. **Logging and metering are first-class**
4. **Support multiple payment rails (not just one)**
5. **Make minimal, targeted changes only**
6. **Pricing must be unified across all payment rails**
7. **All payment rails must resolve to a common pricing unit (STC)**
8. **Token integration must not break pricing consistency**

---

## Unified Pricing Layer (STC) — CRITICAL

The API uses a unified pricing system based on:

→ **Stock Trends Credits (STC)**

* 1 STC ≈ $1 USD (reference value, not a fixed peg)
* All endpoints must map to a fixed STC cost
* Pricing must NOT be duplicated across payment rails

### Rules

* Same endpoint → same STC cost across all payment methods
* Payment rails affect **how payment is made**, not **what is charged**
* Pricing must be centrally defined (e.g., pricing_rules or registry)

### DO

* resolve pricing before payment enforcement
* store STC cost in request context
* use STC as the only pricing source

### DO NOT

* hardcode prices in endpoints
* create rail-specific pricing logic
* compute pricing inside payment verification logic

---

## Payment Architecture (CRITICAL)

This API supports **multiple production payment rails**.

### Active / Production Rails

* **Subscription (Stripe)** → account-based access (monthly STC allocation)
* **x402** → per-request agent payments
* **MPP (Machine Payments Protocol)** → session-based payments

### Future / Planned Layer

* **STOK** → token-based discount and incentive layer

---

## Payment Model (IMPORTANT CONCEPT)

Payment handling is decomposed into layers:

1. **Pricing Resolution**

   * Determine STC cost for the request

2. **Access Policy**

   * Free, subscription, or paid endpoint

3. **Payment Requirement**

   * Is payment required?

4. **Payment Rail**

   * subscription | x402 | mpp | stok | none

5. **Payment Translation**

   * Convert STC → rail-specific amount

6. **Verification**

   * Validate payment based on selected rail

7. **Metering / Billing**

   * Record actual usage and cost

---

## Critical Rule

⚠️ **Do NOT couple the system to a single payment rail.**

All payment-related logic must remain:

* rail-aware
* modular
* extensible
* decoupled from pricing

---

## Payment Adapter Pattern

All payment rails must implement a translation layer:

```
STC → Payment Rail
```

### Examples

* subscription → decrement STC balance
* x402 → convert STC to USD and verify payment
* MPP → deduct STC from session balance
* STOK → apply discount to STC before payment

### Rules

* Payment adapters must NOT define pricing
* Payment adapters must consume STC
* Payment adapters must be interchangeable

⚠️ Never embed payment conversion logic directly in route handlers.

---

## Payment Rails Guidance

### Subscription

* Uses monthly STC allocation
* Must decrement STC per request
* Must enforce balance limits

---

### x402

* Per-request payment model
* Uses HTTP 402 challenge/verify flow
* Must derive payment amount from STC

Ensure:

* correct network (e.g., Base)
* correct token (e.g., USDC)
* explicit error handling and logging

---

### MPP (PRODUCTION)

* Session-based payment model
* Deduct STC from session balance
* May NOT follow x402 challenge flow

System must support:

* session lifecycle tracking
* concurrent session safety
* idempotent authorization and settlement
* accurate session-based logging

### MPP Design Constraints

* do NOT assume request-by-request settlement
* do NOT assume x402-style headers or flow
* do NOT collapse MPP into x402 logic
* maintain session integrity across requests

---

### STOK (Future Integration)

STOK is an **incentive and discount layer**, not a pricing unit.

### Rules

* STOK does NOT replace STC
* STOK provides discount (recommended max: 10–20%)
* All STOK usage must resolve to STC consumption

### Requirements

* prevent arbitrage vs USD pricing
* log token usage explicitly
* support token sinks (burn or reuse)

### DO NOT

* allow STOK to bypass pricing
* allow free access via token misuse
* tie pricing directly to token value

---

## Logging and Metering (FIRST-CLASS)

All API requests must be logged with sufficient detail to support:

* billing
* analytics
* debugging
* multi-rail support

### Required Fields

* pricing_rule_id
* stc_cost
* effective_price_usd
* payment_required
* payment_rail (subscription | x402 | mpp | stok | none)
* payment_status (not_required | presented | verified | failed)
* payment_method
* payment_token
* payment_amount_native
* payment_amount_usd
* discount_applied
* token_used
* session_id (MPP)
* agent_id or customer_id
* request_id
* billed_amount

---

## Logging Rules

* Log ALL requests (success and failure)
* Reflect actual enforcement behavior
* Avoid duplicate or missing records
* Do not remove logging without preserving signal

---

## API Architecture

Expected stack:

* FastAPI backend
* routes under `/v1/`
* middleware for:

  * pricing (STC resolution)
  * auth
  * payment enforcement
  * logging/metering

Deployment:

* AWS EC2 (Ubuntu)
* nginx reverse proxy
* systemd service

---

## Cognition Architecture

Before modifying inference semantics, AI discovery metadata, endpoint previews,
OpenAPI descriptions, x402/MPP metadata, MCP-facing descriptions, or
agent-facing reasoning guidance, read:

`docs/STOCK_TRENDS_COGNITION_ARCHITECTURE.md`

Rules:

* ST-IM is the current baseline inference provider, not the final intelligence layer
* future Causal AI is a first-class future provider
* use provider-agnostic inference concepts where practical
* preserve uncertainty, evidence, explanations, confidence, signal sources, and auditability
* do not hard-code semantic contracts or reasoning interfaces to ST-IM-only concepts when broader inference abstractions fit

---

## API Behavior Rules

When modifying endpoints:

* preserve response schema unless required
* preserve OpenAPI/docs functionality
* ensure headers reflect actual behavior

### Endpoint Access Classification

Before adding or changing any endpoint, explicitly classify it as:

* public/free discovery
* protected authenticated
* paid machine-payment

Public/free endpoints must be aligned across the payment policy provider,
pricing classifier, and API-key middleware. A zero-cost pricing rule does not
make an endpoint public if it is still registered as a payment-gated
EndpointPaymentPolicy route.

Critical endpoints:

* `/v1/`
* `/v1/docs`
* `/v1/openapi.json`

---

## Payment Headers

Headers must reflect actual enforcement and pricing:

Examples:

* x-stocktrends-pricing-rule
* x-stocktrends-payment-required
* x-stocktrends-stc-cost
* x-stocktrends-effective-price-usd
* x-stocktrends-accepted-payment-methods
* x-stocktrends-selected-payment-rail

### Rules

* headers must match real behavior
* do not misrepresent payment requirements
* do not omit pricing information

---

## Implementation Rules for Payment Code

### DO

* separate pricing, payment, and verification logic
* use centralized STC pricing
* ensure adapters consume STC
* ensure logging captures full context

### DO NOT

* hardcode pricing in routes
* assume only x402 exists
* mix verification with pricing logic
* collapse payment logic into simple flags

---

## Debugging Strategy

Always identify failure layer first:

1. nginx
2. service startup
3. FastAPI app startup
4. pricing resolution
5. middleware
6. payment translation
7. payment verification
8. logging/metering

Additionally:

* identify which payment rail is active
* isolate the failing rail before fixing

Fix the **lowest responsible layer only**

---

## Infrastructure-Sensitive Areas

Be careful when modifying:

* main.py (startup)
* pricing middleware
* payment enforcement logic
* logging/metering writes
* config/env loading
* static file handling
* OpenAPI/docs generation

---

## Validation Checklist

### API

* app starts cleanly
* `/v1/` responds
* `/v1/docs` loads
* `/v1/openapi.json` loads

### Pricing

* correct STC cost applied per endpoint
* pricing is consistent across rails

### Payment

* subscription decrements STC correctly
* x402 derives correct payment amount
* MPP deducts session balance correctly

### Logging

* request is logged
* pricing_rule_id is correct
* stc_cost is correct
* payment_rail is correct
* payment_status is correct
* session_id present for MPP

### Safety

* no secrets exposed
* no debug bypasses
* no regressions

---

## Output Requirements

For every task:

1. diagnosis
2. files changed
3. reason for each change
4. validation performed
5. remaining risks

---

## DO NOT

* break payment enforcement
* remove logging
* hardcode pricing into endpoints
* assume a single payment rail
* treat MPP as x402
* introduce breaking API changes
* refactor unrelated code

---

## Definition of Done

A task is complete only when:

* issue is resolved at correct layer
* STC pricing is correctly applied
* payment logic remains accurate across ALL rails
* logging/metering remains complete
* system remains multi-rail compatible
* MPP session behavior is correct
* validation steps are documented

## Stock Trends change control and emergency recovery

Apply these controls to routine work and emergencies. Existing project authority, role restrictions, approval gates and stricter safeguards remain in force. Stop and report conflicts before acting. This workflow grants no new permissions.

### Project folders and baseline

- Windows project path: `%USERPROFILE%\Projects\stocktrends_api`. Confirm the path, remote and branch before use. Keep one owner-designated primary checkout. Obtain explicit owner approval before changing its path, remote or role. Temporary copies never become primary automatically.
- Create new temporary worktrees, review copies and ad hoc test or cache folders outside the entire `Projects` tree, including project subfolders. Use isolated scratch space such as a unique directory under `%TEMP%`. Normal project-defined build outputs and existing required tool-managed paths may stay where the project specifies. Record the purpose, responsible person and cleanup plan. Inspect Git worktree registrations before relocation or retirement. Preserve unique work, ignored files, branches, stashes and evidence.
- Check the working directory, remote URL, default and active branches, status and worktree registrations. Fetch and compare local and remote revisions and divergence. Where deployed, compare live release identity and artifact checksums with the approved source. Record unavailable checks. Resolve unexplained drift before development or obtain an explicit scoped owner exception where permitted. Protect unrelated edits.
- Clean means no tracked changes, staged or unstaged, and no unexplained untracked files. Only expressly permitted untracked paths may be excepted. Record their names only, without inspecting their contents. Respect restrictions on protected paths such as `.codex/`. Never force, reset, silently stash, delete or replace a checkout to pass a check.

### Delivery and closeout

1. Work on a dedicated branch from a verified baseline within the approved scope. Run relevant tests and regressions. Report results, omissions and limitations.
2. Obtain explicit owner authorization covering each push and PR opening, including when the project has no other push rule. Follow stricter project rules on who may act. No direct changes to the default branch. Document scope, exact base and head commits, tests, risks and applicable deployment and recovery steps in the PR or linked handoff.
3. Obtain independent review in the Claude Code app. The reviewer must be independent of authorship of the work and its specification. Use a fresh, read-only session for each review and re-review. Supply the exact base and head, diff, governing instructions and acceptance criteria. Record the verdict, findings and disposition. Correct defects, retest and obtain independent re-review. Stop if review is unavailable or blocking findings remain.
4. Obtain explicit owner approval for the reviewed base and head before merge. Immediately before merging, recheck both commits, required checks and approvals. If either base or head changes, stop, reassess the diff, repeat validation and independent review, and renew owner approval. Only the project-authorized merger may merge. Verify the merge result and record its commit ID. Merge approval alone never authorizes deployment.
5. Obtain the owner's explicit deployment approval for the exact release and explicit approval for any live configuration or data change, including standalone changes. Identify the target, scope, preflight and agreed staging checks, rollback criteria and recovery procedure. Retain the previous release and configuration, verify artifacts against approved source and establish a recoverable data checkpoint where applicable. Stop if recovery is uncertain. Apply only authorized changes. Verify live identity, service health, affected user journeys and data integrity as applicable. Follow the authorized recovery plan on failure and verify recovery. Keep secrets and private data out of evidence.
6. After merge, fetch and fast-forward only the clean default branch in the designated Windows checkout. If another branch is active or synchronization is unsafe, preserve it and report the blocker. Verify local HEAD, the freshly fetched tracking ref and GitHub default branch agree and status is clean as defined above. Check the running version separately where applicable. Record intentional differences, including unreleased commits.
7. Report the PR, reviewed and merged revisions, checks, production state where applicable, Windows path and verified status. Account for temporary workspaces and outstanding exceptions. Engineering keeps the assignment open and follows through while synchronization or required verification is pending.

### Emergency procedure

- State the incident, impact, planned containment, exact steps to defer, risk, rollback and reconciliation owner. Obtain explicit owner authorization covering the specific exception before deviating. Only procedural steps expressly eligible for deferral may be deferred, such as timing of ordinary tests or documentation where project rules allow. Urgency alone waives nothing. An exception cannot override absolute prohibitions, protected paths, role restrictions, security controls or required authorization for live action.
- Capture the starting release and recovery point. Make the smallest authorized reversible change. Record each live change, time, reason, affected files or settings and validation result without sensitive data. Verify recovery immediately.
- Keep deferred work open and prioritized. Reconcile through a branch, PR, tests, independent review and owner-approved merge. For external configuration or data, record sanitized change evidence and verify the resulting state. Verify any deployed artifact, synchronize the primary Windows checkout and close the incident only when outstanding differences are resolved and documented.
