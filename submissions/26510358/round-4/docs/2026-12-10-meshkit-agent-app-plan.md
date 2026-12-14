# MeshKit Agent Superapp & Shop Analysis Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a MeshKit-authentic Agent Superapp (`app/` + `ops/hermes_mcp_server.py` + `ocg/hermes-shop.ocg.json`) and redesign the Shop Analysis Dashboard (`analysis-web/` + `ops/owner_desk.py`) with unified Apple-design-analysis UI/UX and six new analytical modules.

**Architecture:** All changes stay inside `submissions/26510358/round-4/`. `ops/hermes_mcp_server.py` implements the stateless MCP 2026-07-28 + Ed25519 MeshKit trust layer; `ops/owner_desk.py` exposes `/owner/preferences`, `/owner/mesh`, `/owner/trust-paths`, and `/owner/analytics` without breaking any existing `/owner/*` route; `app/` upgrades into a 4-section MeshKit Superapp cockpit; `analysis-web/` rebuilds into `app/analysis/` with 6 views (`overview`, `pnl`, `shop`, `customers`, `agent`, `tools`).

**Tech Stack:** Python 3.13 + `cryptography` (in `~/.venvs/round4/bin/python`), Vanilla HTML/CSS/JS (`app/`), Next.js 15 + React 19 + Tailwind CSS v4 + Recharts + Lucide (`analysis-web/`).

**Spec:** `submissions/26510358/round-4/docs/2026-12-10-meshkit-agent-app-design.md`

## Global Constraints

- Write ONLY inside `submissions/26510358/round-4/` (`AGENTS.md` invariant).
- Never commit API keys, tokens, wallet keys, `.kit/`, or `meshkit.json`.
- Never squash commits; commit after every completed unit of work.
- Preserve 100% backward compatibility for `/miniapp.js`, existing `/owner/*` endpoints, and existing hash URLs (`#pnl`, `#shop`, `#customers`, `#agent`, `#tools`, `#customer=...`).
- Unified color grammar: Action Blue `#0066cc` (light) / `#2997ff` (dark), `#ffffff` / `#f5f5f7` surfaces, tabular numerals on all metrics.

## Review Focus

- Missing or empty data files (`desk_ledger.json`, `customers.jsonl`, `buyer_profiles.json`, `owner_preferences.json`, `meshkit.json`) must return clean empty structures, never 500 errors.
- Malformed JSON or tampered Ed25519 payloads/replayed nonces/exceeded budgets in `hermes_mcp_server.py` must fail closed with JSON-RPC `-32602` and `error.data.meshkit.code`.
- `POST /owner/preferences` and `POST /owner/mesh/execute` must enforce strict input validation and reject oversized/invalid payloads with HTTP 400.
- `app/` must keep working seamlessly even when `/owner/mesh` or `/owner/chain` is unreachable (graceful degradation, never blocking chat).
- `analysis-web/` static export (`npm run typecheck && npm run build`) must emit zero TypeScript or Next.js build errors and publish cleanly into `app/analysis/`.

---

### Task 1: MeshKit Stateless MCP Target Server & OCG Manifest

**Files:**
- Create: `submissions/26510358/round-4/ocg/hermes-shop.ocg.json`
- Create: `submissions/26510358/round-4/ops/hermes_mcp_server.py`
- Test: `submissions/26510358/round-4/ops/test_hermes_mcp_server.py`

**Interfaces:**
- Produces:
  - `ocg/hermes-shop.ocg.json` (OCG v1 manifest for `app.hermes-shop`, `shop.catalog_quote`, `shop.reserve_order`)
  - `ops/hermes_mcp_server.py`: `PROTOCOL_VERSION`, `canonical_payload_hash()`, `sign_request()`, `verify_receipt()`, `HermesMeshTarget.handle_rpc(body, headers, now=None)`, `load_manifest()`

- [ ] **Step 1: Write `ocg/hermes-shop.ocg.json` manifest**
- [ ] **Step 2: Write failing unit tests in `ops/test_hermes_mcp_server.py`** covering `tools/list`, `server/discover`, valid signed off-chain `shop.catalog_quote`, valid signed on-chain `shop.reserve_order` with verified target receipt, and fail-closed rejections (`missing_trust`, `header_mismatch`, `unsupported_capability`, `payload_mismatch`, `invalid_payload_hash`, `invalid_signature`, `replay_detected`, `stale_timestamp`, `budget_exceeded`, `missing_consent`).
- [ ] **Step 3: Run tests with `~/.venvs/round4/bin/python` to confirm failure**
- [ ] **Step 4: Implement `ops/hermes_mcp_server.py`** with exact `meshkit-payload-hash/v1`, `meshkit-request-signing/v1`, `meshkit-target-receipt-signing/v1`, MCP `2026-07-28` JSON-RPC handler, and runnable HTTP server (`PORT=18766`).
- [ ] **Step 5: Run tests and syntax check; verify all pass**
- [ ] **Step 6: Commit**

---

### Task 2: Owner Desk Backend Extensions (`/owner/preferences`, `/owner/mesh`, `/owner/trust-paths`, `/owner/analytics`)

**Files:**
- Modify: `submissions/26510358/round-4/ops/owner_desk.py`
- Modify: `submissions/26510358/round-4/ops/test_owner_desk.py`

**Interfaces:**
- Consumes: `ocg/hermes-shop.ocg.json`, `ops/hermes_mcp_server.py`, existing `owner_desk.py` helpers (`dash()`, `pnl()`, `customers()`, `chain_proof()`, `tools_registry()`, `harness()`)
- Produces:
  - `preferences(query=None)`, `save_preference(body)`, `delete_preference(key)` -> `GET/POST/DELETE /owner/preferences`
  - `mesh_state(now=None)`, `mesh_execute(body, now=None)` -> `GET /owner/mesh`, `POST /owner/mesh/execute`
  - `trust_paths(now=None)` -> `GET /owner/trust-paths`
  - `analytics(days=7, now=None)` -> `GET /owner/analytics`

- [ ] **Step 1: Add failing tests to `ops/test_owner_desk.py`** covering preference CRUD & echo filtering, mesh discovery & off-chain/on-chain execution routing + budget rejection, trust path graph nodes/edges & cashflow bridge, and analytics (overview, 24h hourly, funnel, sku_efficiency, customer_health, agent_roi, empty-file resilience).
- [ ] **Step 2: Run `python3 submissions/26510358/round-4/ops/test_owner_desk.py` to confirm new tests fail**
- [ ] **Step 3: Implement the functions and HTTP routes in `ops/owner_desk.py`** (including `do_DELETE` for `/owner/preferences` and clean error handling).
- [ ] **Step 4: Run both `python3` and `~/.venvs/round4/bin/python` on `ops/test_owner_desk.py` to verify all existing + new assertions pass**
- [ ] **Step 5: Commit**

---

### Task 3: MeshKit Agent Superapp UI/UX (`app/`)

**Files:**
- Modify: `submissions/26510358/round-4/app/app.css`
- Modify: `submissions/26510358/round-4/app/common.js`
- Modify: `submissions/26510358/round-4/app/index.html`

**Interfaces:**
- Consumes: `/miniapp.js`, `/owner/dash`, `/owner/limits`, `/owner/preferences`, `/owner/mesh`, `/owner/mesh/execute`, `/owner/trust-paths`
- Produces: 4-section MeshKit ACP Superapp cockpit (`대화`, `앱·호출`, `메모리·한도`, `신뢰 경로`) + `/analysis` link + `miniapp.offer('owner_preferences', ...)` + upgraded consent gate sheet.

- [ ] **Step 1: Redesign `app/app.css`** with MeshKit `DESIGN.md` visual tokens (light/dark Apple gallery surfaces, Action Blue `#0066cc` / `#2997ff`, desktop 2-column cockpit shell + mobile bottom tab bar, trust-path chain graph styling, ACP app cards, preference cards).
- [ ] **Step 2: Extend `app/common.js`** with `deskDelete`, formatting helpers, and shared routing/status labels.
- [ ] **Step 3: Upgrade `app/index.html`** with the 4-section MeshKit Superapp views (`chat`, `apps`, `memory`, `trust`), interactive ACP capability runner with fail-closed consent confirmation sheet before spend calls, live Preference Memory form/list, Trust Path 4-node chain viewer, and seamless existing chat/card/question/limit behavior.
- [ ] **Step 4: Validate JS/HTML syntax and verify via Node script / local checks**
- [ ] **Step 5: Commit**

---

### Task 4: Shop Analysis Dashboard Design System & Overview + Enhanced Views (`analysis-web/`)

**Files:**
- Modify: `submissions/26510358/round-4/analysis-web/app/globals.css`
- Modify: `submissions/26510358/round-4/analysis-web/components/ui.tsx`
- Modify: `submissions/26510358/round-4/analysis-web/components/chart.tsx`
- Modify: `submissions/26510358/round-4/analysis-web/components/shell.tsx`
- Modify: `submissions/26510358/round-4/analysis-web/lib/store.ts`
- Create: `submissions/26510358/round-4/analysis-web/views/overview.tsx`
- Modify: `submissions/26510358/round-4/analysis-web/views/pnl.tsx`
- Modify: `submissions/26510358/round-4/analysis-web/views/shop.tsx`
- Modify: `submissions/26510358/round-4/analysis-web/views/customers.tsx`
- Modify: `submissions/26510358/round-4/analysis-web/views/agent.tsx`
- Modify: `submissions/26510358/round-4/analysis-web/views/tools.tsx`

**Interfaces:**
- Consumes: `GET /owner/analytics`, `GET /owner/trust-paths`, `GET /owner/mesh`, and all existing `/owner/*` endpoints.
- Produces: Static export in `submissions/26510358/round-4/app/analysis/`.

- [ ] **Step 1: Unify design system** (`app/globals.css`, `components/ui.tsx`, `components/chart.tsx`, `components/shell.tsx`, `lib/store.ts`) around MeshKit `DESIGN.md` tokens, add `overview` view route (defaulting `#` to `overview` while preserving every existing hash).
- [ ] **Step 2: Build `views/overview.tsx`** (Executive Pulse KPIs, Actionable Alerts with direct drill-downs, 24h Hourly Demand/Settlement chart, Conversion Funnel & Drop-off card, On-chain Trust & Cashflow summary).
- [ ] **Step 3: Upgrade `views/pnl.tsx`** with Maroo Trust Path 4-node chain + Cashflow Bridge and SKU Capital Efficiency / Expiry Risk tab (`효율·폐기`).
- [ ] **Step 4: Upgrade `views/shop.tsx`, `views/customers.tsx`, `views/agent.tsx`, `views/tools.tsx`** with 24h Hourly + Funnel section in `shop`, Tier & Affinity distribution charts in `customers`, Token ROI & Tool Reliability chart in `agent`, and ACP routing/consent summary in `tools`.
- [ ] **Step 5: Run `npm run typecheck` and `npm run build`** in `analysis-web/` to publish static export to `app/analysis/`.
- [ ] **Step 6: Commit source and published static export cleanly**

---

### Task 5: End-to-End Verification

- [ ] **Step 1: Run all Python unit tests** (`ops/test_hermes_mcp_server.py`, `ops/test_owner_desk.py`, `python3 -m py_compile` on all modified Python files).
- [ ] **Step 2: Run TypeScript typecheck & production build** (`npm run typecheck`, `npm run build`).
- [ ] **Step 3: Spin up a temporary local smoke test against `owner_desk.py`** on an isolated port/temp dir (or real read-only check) to confirm HTTP 200 on `/analysis`, `/owner/preferences`, `/owner/mesh`, `/owner/trust-paths`, `/owner/analytics`, and fail-closed HTTP 401 without cookie.
- [ ] **Step 4: Verify `git status` and `git diff --stat`** to confirm ONLY files inside `submissions/26510358/round-4/` were touched and no secrets/keys were staged.
