# MeshKit Agent Superapp & Hermes Shop Analysis Dashboard Design

Date: 2026-12-10
Scope: `submissions/26510358/round-4/` only (`AGENTS.md` invariant)

## 1. Intent & Why

Unify Hermes Shop's owner web surface (`https://app.hermes-market.shop/`) and analytics surface (`https://app.hermes-market.shop/analysis`) around the `Q00/meshkit` App-to-App MCP trust architecture and `DESIGN.md` visual grammar:

1. Turn `app/` from a chat-only view into a **MeshKit ACP Superapp Cockpit** supporting ACP capability discovery, hippocampus-style preference memory, off-chain vs. on-chain execution routing, fail-closed consent gates, and Maroo on-chain Trust Path inspection.
2. Provide a real, wire-compatible **Hermes Shop MeshKit Stateless MCP Target** (`ops/hermes_mcp_server.py` + `ocg/hermes-shop.ocg.json`) implementing MCP `2026-07-28`, Ed25519 signed requests (`meshkit-request-signing/v1`), nonce replay protection, budget checks, and target-signed receipts (`meshkit-target-receipt-signing/v1`).
3. Redesign `analysis-web/` with the unified Apple-design-analysis aesthetic, add an **Executive Overview (`개요`)** view, and add high-signal analytics backed by existing shop data (`GET /owner/analytics` & `GET /owner/trust-paths`).

## 2. Goals, Non-Goals, Anti-Goals

- **Goals**:
  - 100% backward compatibility with existing `kit/miniapp.py`, `/miniapp.js`, `/owner/*` endpoints, Cloudflare tunnel rules, and `ops/run_server.sh`.
  - Unified light/dark Apple-design-analysis token system (`#ffffff` / `#f5f5f7` / `#1d1d1f` / Action Blue `#0066cc`, dark `#0b0b0d` / `#161618` / `#2997ff`).
  - Real server-side persistence for Preference Memory (`owner_preferences.json`), real MeshKit execution routing log (`.kit/mesh_executions.jsonl`), and real server-aggregated analytics (`GET /owner/analytics`).
  - Clean local verification (`test_owner_desk.py`, `test_hermes_mcp_server.py`, `npm run typecheck`, `npm run build`).
- **Non-Goals**:
  - Modifying `scripts/round4/`, `weeks/`, `roster/`, or other students' directories.
  - Replacing `kit/miniapp.py` or changing Cloudflare tunnel routing.
  - Re-introducing native iOS/Xcode targets.
- **Anti-Goals**:
  - Committing secrets, wallet keys, `.kit/` runtime files, or `meshkit.json`.
  - Fake/mocked data presented as live shop metrics when real data is absent (always show honest empty states).
  - Breaking mobile usability or keyboard/focus accessibility.

## 3. Approaches Considered

- **Approach A (Selected)**: Integrated MeshKit Superapp (`app/`) + real Hermes MCP target (`ops/hermes_mcp_server.py`) + extended `ops/owner_desk.py` (`/owner/preferences`, `/owner/mesh`, `/owner/trust-paths`, `/owner/analytics`) + redesigned `analysis-web/` static export.
  - *Trade-off*: Touches both backend and frontend, but preserves every existing route and produces a genuinely functional MeshKit superapp + deeper shop analytics.
- **Approach B (Rejected)**: Frontend-only visual refresh without new server endpoints or MCP target.
  - *Trade-off*: Faster, but cannot support durable Preference Memory, real MeshKit signed request/receipt execution, or server-computed hourly/funnel/cohort/unit-economics analytics.
- **Approach C (Rejected)**: Merge `/` and `/analysis` into one Next.js SPA.
  - *Trade-off*: Would require altering Cloudflare tunnel routing and `kit/miniapp.py` static asset serving, creating deployment risk.

## 4. Architecture & Interfaces

### 4.1 Visual System (`Q00/meshkit/DESIGN.md`)

- Light surfaces: canvas `#ffffff`, parchment `#f5f5f7`, pearl `#fafafc`, hairline `rgba(0,0,0,0.08)`.
- Dark surfaces: canvas `#09090b`, parchment `#141416`, card `#18181b`, hairline `rgba(255,255,255,0.10)`.
- Single interactive accent: `#0066cc` (light) / `#2997ff` (dark).
- Semantic colors strictly reserved for data/status: success `#15803d` (`#4ade80`), warning `#b45309` (`#fbbf24`), destructive `#dc2626` (`#f87171`).
- Tabular numerals (`font-variant-numeric: tabular-nums`) on all KPIs, ranks, tables, and timestamps. No decorative gradients or heavy shadows on chrome.

### 4.2 MeshKit Stateless MCP Target (`ops/hermes_mcp_server.py` + `ocg/hermes-shop.ocg.json`)

- Wire-compatible with `Q00/meshkit/meshkit-py` (`MCP-Protocol-Version: 2026-07-28`, `ai.meshkit/trust`).
- Exposes two Hermes Shop capabilities:
  1. `shop.catalog_quote` (`risk: read_only`, `consent: remember_for_app`, `requiresPayment: false`, `routingHint: offchain_app_call`) — quotes live catalog/stock items from `card.json` / `harness_check.json` / `benchmark.json`.
  2. `shop.reserve_order` (`risk: spend:money`, `consent: budgeted_per_invocation`, `requiresPayment: true`, `asset: OKRW`, `routingHint: onchain_payment`) — validates budget (`budget_krw <= approved_budget`), records reservation, returns order id and target-signed Ed25519 receipt.
- Fail-closed validation: rejects missing trust meta, mismatched HTTP/body headers, unsupported capability, tampered payload/hash, stale/future timestamp, replayed nonce, unknown/imposter caller, invalid Ed25519 signature, missing user consent, and exceeded budget with JSON-RPC `-32602` + `error.data.meshkit.code`.
- Uses `cryptography` Ed25519 (installed in `~/.venvs/round4/bin/python`) with graceful error reporting if unavailable.

### 4.3 Owner Desk Backend Extensions (`ops/owner_desk.py`)

All existing `/owner/*` routes stay unchanged. New routes:
- `GET /owner/preferences?query=...` — returns durable preferences from `owner_preferences.json` (hippocampus promotion metadata: `key`, `value`, `category`, `importance`, `status`, `source`, `updated_at`), with optional keyword filtering.
- `POST /owner/preferences` — validates and upserts a preference (filters blank/echo entries, promotes durable rules, persists atomically to `owner_preferences.json`).
- `DELETE /owner/preferences?key=...` — removes a preference by key.
- `GET /owner/mesh` — returns ACP app directory (Hermes Shop OCG manifest + local forged tools grouped by risk/consent + `meshkit.json` configured targets if present without leaking secrets) and recent execution routing records (`.kit/mesh_executions.jsonl`).
- `POST /owner/mesh/execute` — routes an off-chain or on-chain-policy-checked capability call (`shop.catalog_quote` off-chain, `shop.reserve_order` with consent/budget check, or local preference/limit check), records a structured `ExecutionRecord` with signed receipt metadata in `.kit/mesh_executions.jsonl`, and returns the execution + receipt.
- `GET /owner/trust-paths` — wraps `chain_proof()` and ledger settlements into MeshKit `TrustPathRecord` objects (`request -> payment -> receipt -> status` graph nodes/edges, wallet reconciliation `ledger` vs `balance`, cashflow summary of supply purchases vs customer settlements vs waste/fees).
- `GET /owner/analytics?days=7` — aggregates deeper shop intelligence from existing files (`desk_ledger.json`, `customers.jsonl`, `buyer_profiles.json`, `wanted.jsonl`, `harness_check.json`, `benchmark.json`, `logs/llm-shim.jsonl`, `logs/react.jsonl`, `notes.md`):
  - `overview`: rank, rank delta, score proxy (`book/revenue/stars` breakdown when available), 7d operating profit, 24h conversion rate, on-chain verify ratio, prioritized `action_items[]`.
  - `hourly`: 24-hour buckets (0..23 KST) of customer inquiries, checkouts issued, ledger settlements, and conversion rate.
  - `funnel`: multi-stage conversion funnel (`inquiries -> checkouts -> settlements -> verified_onchain`) + drop-off breakdown (`out_of_stock`, `no_checkout`, `repeat_reply`, `open_issue`).
  - `sku_efficiency`: per-SKU revenue, gross profit, margin %, waste cost, waste %, net profit after waste, sales velocity (units/day), and status tag (`core`, `watch`, `bleed`).
  - `customer_health`: tier breakdown (`regular`, `returning`, `new`, `at_risk`, `lost`), affinity histogram (5 buckets from `-1.0` to `+1.0`), repeat buyer rate, daily affinity trend.
  - `agent_roi`: daily token spend vs. settlements & operating profit, tokens per settlement, and top tool reliability (success rate & error count).

### 4.4 Agent Superapp Frontend (`app/index.html`, `app/app.css`, `app/common.js`)

- Keeps `<script src="/miniapp.js"></script>`, PWA `<head>` tags, `miniapp.offer('show_card' | 'owner_limits' | 'ask_owner' | 'owner_preferences')`, consent gate (`#consent`), thread replies, and limit change confirmation gate (`#lgate`).
- Adds a unified responsive **MeshKit Superapp Cockpit**:
  - Top live status bar: agent status dot, compact market/rank/on-chain pill, direct link to `/analysis`.
  - Desktop left navigation rail / mobile bottom tab bar with 4 modes + `/analysis` handoff:
    1. **대화 (Chat)**: clean chat stream, quick prompt chips, card threads, agent questions.
    2. **앱 · 라우팅 (ACP & Routing)**: discovered ACP apps gallery (Hermes Shop, DailyMart/external targets, Page tools), risk/consent badges, one-tap off-chain quote & on-chain budgeted execution test (always gated by consent sheet for spend calls), and recent execution receipt feed.
    3. **메모리 · 한도 (Memory & Limits)**: Preference Memory editor (key/value/category/importance) + active durable rules list + wallet-proportional spend ceilings + one-tap emergency purchase stop.
    4. **신뢰 경로 (Trust Path)**: MeshKit 4-node visual trust chain (`Request → Payment → Receipt → Status`) for recent Maroo settlements, wallet vs. ledger reconciliation card, and Maroo explorer links.

### 4.5 Shop Analysis Dashboard (`analysis-web/` -> `app/analysis/`)

- Redesigned shell (`components/shell.tsx`, `components/ui.tsx`, `app/globals.css`) aligned with `DESIGN.md` (clean sidebar with Agent App switcher, crisp typography, quiet surfaces, Action Blue highlights).
- 6 views (`overview`, `pnl`, `shop`, `customers`, `agent`, `tools`; default landing view `overview`, preserving all legacy hash links):
  1. **개요 (`views/overview.tsx`)**: Executive Pulse KPIs + Actionable Alerts list + 24h Hourly Pulse chart + Conversion Funnel bar + On-chain Trust status.
  2. **손익 (`views/pnl.tsx`)**: Upgraded KPIs + Maroo Trust Path & Cashflow Bridge + Income Sankey + Daily Performance + ABC / Margin Matrix + **SKU 자본 효율·폐기 리스크 탭** + Product P&L table.
  3. **가게 운영 (`views/shop.tsx`)**: Restock candidates + Wanted shortages + Sales/Rank area chart + **24시간 시간대별 수요·정산 히트맵 & 전환 퍼널** + Competitor positioning & table + Experiments.
  4. **고객 (`views/customers.tsx`)**: KPIs + **고객 등급 구성 & 호감도 분포 차트** + Filterable customer table + Conversation detail drawer.
  5. **에이전트 (`views/agent.tsx`)**: Execution pulse + **에이전트 ROI (일별 토큰 대비 정산·이익 효율)** + Checks, Changes, Activity.
  6. **도구 (`views/tools.tsx`)**: MeshKit capability registry view with risk/consent/routing badges + version & error inspection.
