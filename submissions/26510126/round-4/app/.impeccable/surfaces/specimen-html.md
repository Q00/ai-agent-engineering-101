---
version: 1
slug: "specimen-html"
primary_target: "specimen.html"
related_targets: ["status.html","index.html"]
---

# Surface: 골목 가게 mini app, sketch system v2 (specimen first, then every tab)

Mode: Operate. Owner on a phone checks the shop's health and answers "내 차례". Code-led (app screens).
Scope now: `specimen.html` (every part of the new system at 390, light and dark), then 현황 → 채팅 → 티켓 → 재고 → 장부.
Constraints: data contracts, miniapp.js hooks, tab frame and 44 px targets stay; KWCAG 2.2.

## Direction contract

THESIS: The shop's back room is the owner's sketchbook: every frame is drawn by hand in Excalidraw's line, while
the facts inside stay printed-clean. It refuses the category default of grey cards with one accent.

OWN-WORLD: Excalidraw canvas: white with a dotted grid (dark: #121212 with dim dots), ink #1e1e1e strokes 2 px with
wobble, no shadows. Excalidraw pastel hachure fills carry state (amber=내 차례, blue=반영·검증, green=완료, red=손실/STOP,
violet=focus/selection like Excalidraw's selection box). Hermes orange is a highlighter swipe, never a fill of chrome.
Titles, tabs and labels in Poor Story (Gaegu tried first: its Hangul jamo scatter; comparison sheet in review/fonts), digits inside them fall to D2Coding; body Pretendard, numbers D2Coding. Orange appears only as the wallet swipe and the current-tab scribble; act-now buttons and 경보 are amber (amber = 내 차례), Claude's bubble is Excalidraw violet, tool chips are paper. Chips and buttons are CSS-wobbled (294 chips are too many for rough.js); panels, cards and the chart are rough.js.

STORY: The owner sees how the shop is doing, what is wrong, and what is theirs to do; they tap 허용/거절 or write.

FIRST VIEWPORT: Header: mascot avatar, 골목 가게, status, five tabs with a scribbled orange underline on the current
one. Below: the wallet panel, double hand-stroked, the wallet number with an orange highlighter swipe, rank line,
hachure-filled sketch chart. Then two drawn stat tiles.

FORM: pinned by the owner; seed: none (pinned) — "Excalidraw 스럽고 좀 더 귀엽고 다정한 디자인", plus confirmed: hand-drawn
frames only, clean text/numbers, orange highlighter, shopkeeper doodle mascot. Signature move: the highlighter swipe
(one per screen, on the number that matters) and strokes that draw themselves in once on load.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
