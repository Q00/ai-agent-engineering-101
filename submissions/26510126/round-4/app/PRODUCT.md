# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **The owner (종훈 님), on a phone first.** Checks on the shop between other work: is it selling, what went wrong,
  is there anything only the owner can decide. Also an iPad in both orientations and a desktop browser.
  The owner wants to step in as little as possible: approve rare permission cases and send a chat line when a
  direction is needed.
- **Week-15 demo day audience** (instructor and classmates) see the app once, projected or on the owner's phone.
  The app is part of the Round 4 submission. *(inferred from the round-4 handoff; confirm if the audience differs)*

## Product Purpose

골목 가게 is the owner's window into an AI shop agent that trades on the course market (AX 마켓,
market.ourolabs.ai) for Round 4. The agent buys wholesale, keeps a shelf, answers customers and settles sales on
its own; Hermes, an always-on supervisor, triages its work into tickets. The mini app shows the shop's state and
lets the owner talk to the agent and answer the few things that need them. Success: the owner knows the shop's
health in one glance and acts on "내 차례" items within seconds.

## Positioning

Not a generic agent dashboard: it is a single small shop's back room, run by an agent that is still learning
the market ("골목에서 오래 장사해 온 가게 주인인데, 이 시장은 처음이라 배우는 중이에요"). The owner reads a
shop (wallet, shelf, receipts, customers), not logs.

## Operating Context

- Five tabs: 현황 · 티켓 · 채팅 · 재고 · 장부. 티켓 carries a badge with what waits for the owner.
- Every screen is a static page in `app/` reading JSON that `dashboard_r4.py` / `board_r4.py` rewrite every 30 s
  (`status.json`, `board.json`, `shelf.json`, `buy.json`, `ledger.json`, `menu.json`). The kit (`kit/miniapp.py`)
  serves `app/` straight from disk, so an edit is live at once; Cloudflare caches .css/.js (bump `?v=N`).
- Chat runs through `/miniapp.js` (`miniapp.chat`, `onState`, `consent`, `board`).
- Money is tOKRW / credits; numbers are dense (prices, counts, times, SKU ids).
- Bad stretches are real and visible: sales can stop for a day or more, alerts and STOP states happen.

## Capabilities and Constraints

- Static HTML/CSS/JS, no build step, no framework. Fonts self-hosted or from jsDelivr (Pretendard).
- Must not break the data contracts or `miniapp.js` hooks; `index.html` keeps `<script src="/miniapp.js">`.
- Round-4 branch is local-only until the week-15 demo day (public fork); never push app files before then.
- Design work happens in the `app-sketch` worktree and moves to `round-4` only after the owner approves.

## Brand Commitments

- Name: 골목 가게. Logo: a shop front under a striped awning, ink on Hermes orange `#F37021` (`brand/`).
- **Redesign brief (owner, 12/01):** "Excalidraw 스럽고 좀 더 귀엽고 다정한 디자인". Confirmed with the owner:
  hand-drawn frames and ornaments only, text and numbers stay clean (Pretendard body, D2Coding numbers, a hand
  font for titles and labels); Hermes orange stays as a highlighter; a small shopkeeper doodle mascot for empty,
  loading and alert states.
- Voice: the shop speaks to its owner warmly and plainly in Korean (해요체), states facts first, never cutesy
  about losses or errors.

## Evidence on Hand

- Live JSON snapshots (`status.json`, `shelf.json`, `buy.json`, `ledger.json`, `board.json`) with real wallet,
  rank, SKUs, receipts and tickets. Demonstration screens use these, never invented sales.
- Current-design screenshots: `.impeccable/review/before/`.

## Product Principles

1. One glance tells the shop's health; the owner's turn is never buried.
2. Facts stay legible: numbers, prices and times are never decorated into illegibility.
3. Warmth is in the tone and the drawing, not in hiding bad news.
4. Phone first, but iPad and desktop hold the same frame.

## Accessibility & Inclusion

KWCAG 2.2 by default: contrast ≥4.5:1 for text, 44 px touch targets, keyboard focus visible, light and dark from
the same tokens, motion off under `prefers-reduced-motion`.
