# The shop's screens: one look

## The app is one page (12/11, owner) — read this first

`app/index.html` is a React SPA built from `~/Developer/r4-app-react` (`bun run build`, then `dist/` → `app/index.html` +
`app/assets/`; `app/BUILD.txt` names the source commit). The static pages, scripts and styles the sections further below
describe are kept in `../app-static-20261211/`; their rules still hold unless this section says otherwise.

- **Addresses.** Screens live in the hash: `#/stock #/guests #/ledger` (가게), `#/chat`, `#/status` (설계), `#/dev` (운영).
  The old addresses forward: `/stock.html` → `#/stock` and so on, `/?tab=chat` and `?user=` → `#/chat`, `/board.html` →
  `#/chat`, `/dashboard.html` → `#/status`, `/buy.html` and `/shelf.html` → `#/stock`. A bare `/` opens `#/stock`.
- **Drawn once.** The header (name, status line, four doodled tabs, light/dark switch, ⋯) and, on 가게, the sign with its
  awning and the 재고·손님·장부 switch are mounted once; a tab or view change only replaces what is below them.
- **The same header on every tab.** The status line is the freshness of `status.json` (`generated_at`, stale after 120 s,
  then "HH:MM 기준 · 끊김" in words too) and the mascot's face (happy · talking while the agent answers: open eyes and a speech bubble with three dots, still · worry when stale). The
  ⋯ menu opens on every tab.
- **One column.** On wide screens the header and every page share one 760 px column (`--frame`); on a phone nothing changes.
- **No zoom** (owner's call over KWCAG text enlargement): `user-scalable=no`, `touch-action: pan-x pan-y`, iOS gesture and
  two-finger moves cancelled; fields are 16 px on touch screens. Desktop ⌘+ still works.
- **The frame follows the visible area.** `.app-frame` is fixed to `visualViewport` (`--app-h`, `--app-y`), so a focused
  field sits right on the iPhone keyboard on every screen; while the on-screen keyboard is up (`html.kb-open`) the chat's tabs
  fold (12 px above the drawn rule), the box loses its home-indicator margin and the consent card shrinks to one line.
- **Light and dark.** The switch flips what is on screen and forgets the choice when it matches the system; applied before the
  first paint; 0.35 s cross-fade unless reduced motion; other browser tabs follow.
- **Intro once per visit** (strokes drawing in, the awning unrolling, the highlighter swipe): `sessionStorage['gg-intro']`;
  never under reduced motion.
- **Screen changes.** Focus stays on the tab or switch just pressed; the new screen's name is said by one live region.
  A new tab starts at the top; a 가게 view switch keeps the switch in view; pressing the current tab scrolls back to the top.
- **States.** Loading, failure and empty use one look: a hand-drawn panel with the mascot (wait · worry · empty basket).
  Failure lines say what keeps working ("가게는 그대로 돌아가요. 잠시 뒤 다시 읽어요."). Speech is 해요체 everywhere.
- **Colour roles** (12/01 sketch v2, kept on 12/11). Orange (`--primary` #F37021) is the brand and a highlighter only:
  the current tab's scribble, the one highlighter swipe per screen, charts (`--chart`), orange text as `--accent-ink`.
  **Amber means 내 차례** (`--pa-amber`): 보기, 허용 and the other act-now buttons, the chat badge, quotes waiting for the
  owner; ink text on it. **Violet is where you are** (`--sel`, `--focus`, `--pa-violet`, Excalidraw's selection colour):
  the selected 재고·손님·장부 segment and chips, the focus ring, Claude's bubble. Pastels (`--pa-*`) fill states, their
  deep steps (`--in-*`) are the text on them; red only for loss and stop. The 로그인 button on 운영 is the one solid orange.
- **Components stay in their own box.** No global ids, document lookups, document/window listeners or bare timers in
  screens (`scripts/check-rules.mjs` in the build); timers run only while visible.
- **New builds reach open apps.** On every return to the app and once a minute the page compares its script with
  `index.html` and reloads on a new build, unless a message is being typed.
- **Checks** (in `~/Developer/r4-app-react`): `scripts/verify.mjs` (the seven decisions), `scripts/compare.mjs` (old ↔ new
  pairs), `scripts/review-fixes.mjs`, `scripts/a11y-states.mjs`, `scripts/motion-capture.mjs`; reports in `compare/`
  (`REPORT.md`, `A11Y.md`, `DESIGN-REVIEW.md`).

## Before 12/11: the static pages


Every screen of the shop (현황, 채팅, 가게 = 재고 · 장부) uses `app/ui.css`. Since 11/27 every screen is a
static page in `app/` that reads its data as JSON: 현황 is `app/status.html` over `app/status.json` (dashboard_r4.py writes
it every 30 s; `/dashboard.html` forwards there), 보드 is `app/board.html` over `app/board.json`.
The look is webtoon-review-board's design system with Hermes orange as its one accent; the frame is the mini app's.

## Gen 3 (12/02, owner): three tabs, read together

This section overrides the older bullets below where they disagree (the 티켓 board, the five tabs, the 지시 sheet).

- **Tabs: 가게 · 채팅 · 설계 · 운영** (`header.js`; 12/03 reorder, 설계 was 현황; 12/09 운영 added, first named 개발). 가게 is two pages under one tab, `/stock.html` (재고) and `/ledger.html`
  (장부), switched by `nav.seg` at the top of the page; their addresses did not change. `/` is still the chat.
  The 채팅 tab carries the `.badge` with consents that wait for the owner (`shell.js`); there is no ticket board and
  no 지시 sheet (gen 3 has no directives). `/board.html` forwards to `/`, `/dashboard.html` to `/status.html`.
- **운영 (12/09, owner; 개발 → 운영 after the design review: 설계 reads how the shop is built, 운영 runs it)** is a fourth tab (`dev.html` + `dev.js`): owner login with `.kit/owner.key` (not the access
  code), the switches (`flags-ui.js`, shared with 설계 › 스위치), drain restart, A/B switchback, the agent's experiment,
  by-flag comparison, reset and the change log. Reading tabs and the operating tab stay apart. Everyone the app lets in
  sees every value; without the owner session (and always for an ally's view-only code) every control is disabled.
- **현황 is a reading screen, not a scoreboard** (`status.html` + `status-gen3.js` + `status-gen3.css`, the last scoped
  to `main.g3`). Order: 지금 (can it sell, last settlement, wallet and rank, self-stop hours) · 무엇을 지키나 (purpose,
  three principles, three nevers, goal length) · 어떤 구조로 (four folds: memory layers with the summary's slots,
  consolidation cycle, the kit's four fact checks with their counts, watch-only supervision) · 무엇이 바뀌었나 (gen 2's
  five mistakes, the gen 3 device that catches each, its count now) · 잘 배우고 있나 (lessons with belief and the
  21:00 reading's value, the day's digest, numbers with gen 2 dashed and gen 3 solid on a days-since-start axis, the
  V2 questions as ● ◐ ○) · one action, "앱 채팅에서 말하기". No pass marks, no target lines; red only for 판매 멈춤
  (and losses in 장부). Data: `/status.json` from `app_gen3.py` (shape: `design/gen3-status/status-gen3.sample.json`).
- **English files, Korean screen.** Gen 3 agent files are English. The screen shows Korean first and the English
  original folded under "영어 원문" (one "모두 보기" toggle per group). A line the model translated (the kit's
  consolidation call, `.kit/lessons.ko.json`, `ko_by: "model"`) carries a dotted-underlined "옮김"; the kit's and the
  app's own dictionary lines (`"kit"`, `"app"`) carry nothing; an untranslated lesson shows its English and
  "아직 옮기지 못해 원문 그대로 보여요". Nothing is translated by guess.
- **Consents** wait as a one-line card right above the message box (`#cbar`, amber button 보기); the sheet opens only on
  보기, so the talk is never covered. The sheet speaks 해요체 and shows the tool name small after the sentence.
- **An ally's view-only code** (GET only) sees every tab. `shell.js` learns it once per session (a POST that changes
  nothing returns 403 "view-only guest code") and marks `body.view-only`: the chat's form becomes a one-line notice,
  no consent sheet, no badge.

## Rules
- **One accent.** *(11/24 rule; since 12/01 the colour roles in the SPA section at the top hold: orange is brand and highlighter, amber is 내 차례, violet is where you are.)* Hermes orange `#F37021` with black text on it (white on orange is 2.9:1). Orange text on white is
  the darker `--accent-ink`. In the chat (11/24, the owner's choices): the owner's bubble is the soft orange with ink text,
  Claude's is `--bubble-strong` `#B4490C` with white text (5.39:1) and signs "by Claude" inside, the agent's is grey on
  the left; no name labels above bubbles; a reply's quote (`>` or an old `↪`) sits in a small tinted box
  above the owner's words; the kit's English notices show as centred Korean system lines ("2분 안에 답하지 않았어요." and "메시지는 그대로 있으니…", one sentence a line); owner and agent bubbles carry a 1 px `--line-strong` edge; a change of
  speaker adds 12 px. A reply quote starts with `>`, not `↪`, which
  iOS draws as an emoji. Red (`--danger`) is for errors, losses and STOP only.
- **Times and dates in the chat** (11/25, the owner's Telegram as the model). Every bubble carries its 24-hour time at
  the bottom right (`.stamp.time`, D2Coding 12 px, the bubble's own ink at .72; in Claude's bubble at full ink after
  "by Claude", now also full ink, 5.39:1). The time sits in the corner and a hidden 48 px gap at the end of the words keeps
  it on the last line when there is room, as Telegram does. A date pill (`.day`: 오늘, 어제, 11월 24일 (화); the year when it is not this year) marks each
  new day, and while the person scrolls the date of the topmost message floats at the top (`#daytip`, a zero-height sticky
  strip so nothing moves, a tinted pill with `--line-strong` edge that stands apart from bubbles in dark; it stays while
  the finger is down or the list still moves and fades 3 s after both stop (owner, 11/25), and a scroll that starts with a date pill
  already on screen does not bring it up (owner, 11/26), not on the redraw's own jump to the end, `aria-hidden`). Copy and reply leave the time out.
- **Type.** Pretendard (variable, dynamic subset, swap) for every text role since 11/24: chosen over Wanted Sans, SUIT,
  Noto Sans KR, IBM Plex Sans KR, Gmarket Sans and Nanum Gothic by a specimen review (Hangul and Latin even in colour,
  bold holds in dark mode) and measurement (215 KB / 8 files like Nanum's 207 KB / 19; narrowest Hangul; Gmarket
  1.24 MB and SUIT 626 KB without swap were out). Sizes: name 15/700, panel titles 16/700, switch 13/700 (600
  idle), labels and system lines 12/400 at 1.45, chat 15/400 at 1.6, quotes 12/400 at 1.5, rank line 15/700 + 13/500. Every number (money, counts, times, ids) is D2Coding: `.num`, `.value`, `.big`,
  `.time`, `.mono`. D2Coding is a 12 KB subset served from `app/` (digits, Latin, punctuation; `font-display:swap`;
  licence `app/D2Coding-OFL.txt`) limited by `unicode-range` to digits and their punctuation, so Hangul and spaces in a
  number cell fall back to Pretendard (11/30); key-value values are Pretendard unless they are numbers (`.num`).
- **Frame** (11/27, owner; reordered 11/30). Five tabs, 현황 · 티켓 · 채팅 · 재고 · 장부, in every page's `header.app-head`: `.ident` (avatar, name,
  `.status` dot), `nav.tabs`, and one `⋯` button (`.morebtn`). On a phone the name row keeps ⋯ at its right and the tabs
  fill a second row; the current tab's 3 px orange underline is the header's one decoration (it replaced the full-width
  line). From 900 px it is one row with the tabs in the centre. While the chat's message box has focus on a phone the
  tabs fold away (`body.typing`) so the talk keeps its room. The 티켓 tab (`board.html`, was 보드 inside 현황 until 11/30) carries the `.badge` with what waits for the owner. `/shelf.html` and `/buy.html` forward to 재고.
  ⋯ opens `#menu`: a bottom sheet on a phone, a 340 px panel under the button from 900 px, with the rows of
  `app/menu.json` (model, Claude 조언팀, 감시; written by dashboard_r4.py), 앱 주소 복사 and the kit's credit.
  `app/shell.js` fills the menu and the 티켓 tab's count. The chat header also has a clock button that opens the
  지시와 보낸 메시지 sheet: a modal `<dialog>` bottom sheet rising to just under the header, ✕ in its head, Esc and the
  backdrop close it, focus returns to the button. Each page carries the same header markup.
- **보드** (11/27). Cards from `app/board.json` (board_r4.py) and the agent's MeshKit consents. 내 차례 cards are
  always open with their actions (`.bcard.mine`, orange edge): a consent has 거절/허용, an order shows its draft in the
  owner's bubble colour (`.draft`, `--accent-soft`) with 복사/보내기; 보내기 waits 5 s with 되돌리기, then posts the
  draft as the owner's chat message. Other cards are `details.move` rows. Phone: 내 차례 on top, then one column chosen
  by chips; 900 px and up: five columns with 내 차례 in the middle. `#12` in a chat bubble links to `/board.html#c12`.
- **Body.** A screen other than the chat is `body.screen` with `main.page`: panels (`.panel`, `.panel.accent` for the
  one number that matters most), a two-column `.stats` grid that stays two columns on a phone, lists (`.list`), and
  key-value tables (`.kv`). Section titles are `.panel h2`; small labels are `.label` and `.sub`.
- **States.** A live connection is an orange status dot (`--ok`; the owner found grey odd for 시장에서 거래 중). An alert
  is a solid orange chip (`.tag.alert`), so the two stay apart by shape; a stop a
  solid red one (`.tag.stop`), neutral `.tag`/`.tag.ok` grey; `.up`/`.down` for gains and losses. A stale or failed
  refresh turns the dot red and says so (`body.stale`). Alerts read in Korean with what to do.
- **Charts.** One 2px line in `--chart` (the accent's step that passes dataviz's lightness and 3:1 checks: light
  `#D9601A`, dark `#E8682A`), a 10% wash, a dashed reference at the start capital, the range labelled at the left, an
  8px end dot and a touch/hover readout. No hero stripe on the left of a panel: the hero has a full orange outline.
- **Phone first.** 390 px wide with no sideways scroll (`overflow-x:clip`), light and dark from the same tokens, motion
  off under `prefers-reduced-motion`. When the keyboard opens, the chat follows the visible area's height and its offset
  (`--app-h`, `--app-y` from `visualViewport`), so the header stays on top and the message box sits on the keyboard
  (11/25, the owner's iPad: the offset alone had pushed the header off and left a gap).
- **Wide screens** (iPad landscape, PC; 11/24 after the owner's iPad photos). Every header is `header.wide`, so it sits at
  the same place on chat and 현황 and switching does not jump. The chat's talk (`#log`, 728 px) and input share one
  centred column with no side rules. 현황 shows the ticket-board disclosure and shop structure after the shop summary,
  followed by supervision. From 900 px the alerts and tools sit beside one another, with recent activity below.
- **Shop tabs** (11/30). `dashboard_r4.py` refreshes `shelf.json`, `buy.json` and `ledger.json` every 30 s, and reads the
  next wholesale window from the market's public `/api/restock`.
  - **재고** = 선반 + 매입, one glance: 만료 임박 | 다음 도매 창 on top, then 선반 | 매입 (two columns from 760 px).
    Every list is the same compact row (capsule · name · right meta / numbers line; the name may take two lines on a
    phone), 10 shown, the rest folded under a 44 px "전체 …" row. 선반 chips: 전체 · 잠금, plus 비정상 only while the
    shop card's stock differs from the sellable stock. 매입 chips: 이력 (one row per purchase, step trail 견적 → 결제 →
    원장) · 후보.
  - **장부**: a day divider (날짜 ── 거래 N건), the 일계표 as four tiles (판매 · 매입 · 폐기 · 순이익, a loss in red, a
    one-line formula note), then the receipts as compact rows with a small PNG icon; the PNG keeps every field.
  - One time format: today `17:24`, other days `11/29 17:24`; seconds only on the window's open and close.
- **돌아가는 것 · 30분 점검 회차** (12/01, owner: "what runs when and how is not on the board"; refined the same day "like 재고·장부"). Two folded panels after 가게 구조 (`details.struct`, a one-line sum in the summary), side by side from 900 px (`.ops-pair`). Data: `status.json` `ops` from dashboard_r4.py `ops_data`, read-only from `~/.hermes` (jobs.json names·periods·states, state/round4_check_gate.jsonl, cron/usage_audit.jsonl; no prompt text). Both use the 재고·장부 parts: four `day-tiles` on top (돌아가는 것: 오늘 점검 · 회당 토큰 · 전후 차이 in `--danger` when cost rose · 오늘 합계; 회차: 정시 · 게이트가 깨움 · 건너뜀 · forge만으로), `stock-sec` subheads, compact rows (capsule · name · right meta / numbers line). Capsules: 코드·스크립트 neutral, 모델·게이트→모델 amber (`res-quote`, costs tokens), 건너뜀 green (`res-paid`), 오늘 blue (`res-restock`). Day rows carry a 96 px `.ops-meter` in `--chart`. The slot strip is one 12×18 cell per 30 minutes (grey = top of the hour, orange = woken by the gate, outline = skipped; `aria-hidden`, legend and tiles say the same), then each slot as `details.move` with the compact row in its summary: reason numbers shown, their names in `.sr-only`, the full reasons on a tap. Numbers only, no reading of them.
- **Status colours** (11/30, owner: hoon-ticket's board). Orange stays the one brand accent. A second, limited set marks
  workflow state only: `--st-*` amber (내 차례 / 견적), blue (반영·검증 / 원장 매입), green (완료 / 결제 성공), on 티켓
  column heads and 매입 result capsules. Light-mode capsule text is darkened to ≥4.5:1 on its tint.
- **전체 보기** (11/24, owner). A long list shows its first rows and `전체 보기 · N` (N = all). The script opens
  `dialog#full`: the whole screen on phones and tablets (landscape keeps the chat's 760 px column), a centred 760 px
  sheet over `--scrim` on the web (≥1280 px with a mouse); its head sits exactly where the page header is (same edges, padding, 65 px, ✕ where the switch is, with the switch's edge); ✕ 44 px, Esc, or a click outside the web sheet closes it
  and focus returns to the summary; every row shows unfolded there; it is rebuilt on each 30 s refresh.
- **Rows unfold on a tap** (11/24, owner): 감시 경보, and 최근 행동 rows are all
  `details.move`: a two-line muted preview (`aria-hidden`, the whole text follows), a tap shows the whole text in the
  brighter `--text-soft` (a question in `--text` over its answer, an alert's English original as a small `.orig` line).
  A chevron marks only rows with more to show (`.can`, set by the script); the row's top padding is part of the
  tap area (≥ 52 px). Without the script the
  `<details>` unfold. 만든 도구 shows three rows of chips (90 px) and its 전체 보기 only when they overflow.
- **Fixed header** (11/24, owner). On 현황 the body is a 100dvh column and only `#pane` scrolls (overscroll contained),
  so a pull past either end bounces the content, never the header. Targets: tabs and buttons at least 44 px.
- **Reviewed 11/24** with impeccable (critique and audit), hallmark (audit) and dataviz; findings kept as false
  positives: the avatar initial read as an eyebrow, the typing dots (a real state), no Hallmark stamp (not a
  Hallmark build).

## Every design change
Run the three checks each time (the owner's rule, 11/24), then look at 390 px in light and dark:
- impeccable: critique (two isolated assessments: design review, and the detector with measurements) and audit
- hallmark: `audit` (sloplint `--scope app`)
- dataviz: whenever a chart or stat tile changes, validate its colours with `validate_palette.js`
Report what was fixed and which findings were left as false positives, with the reason.

## A new screen
1. Write it as `app/<name>.html` (or a page the dashboard writes there), link `/ui.css`, and use the parts above.
2. If it is a top-level screen, update `nav.tabs` across all pages and mark its active link with `aria-current`.
3. Check it at 390 px in light and dark with the stub `miniapp.js` before it goes live (the kit serves `app/` straight
   from disk, so a change is live at once).
4. Keep `<script src="/miniapp.js"></script>` in `index.html` (ROUND4.md: the one line the kit needs).

- All chat bubbles (agent, owner, Claude) render light Markdown (owner, 11/26): `**bold**`, `*italic*`, `` `code` ``, `~~strike~~`, `#` headings as bold lines,
  `-`/`*` list markers as `•`, `[text](https://…)` links; code-fence lines are dropped. Text is HTML-escaped first, so only
  these marks become tags.

## Logo (11/26, owner: like hoon-ticket)

- **Mark:** a shop front under a striped awning, ink `#0a0a0a` on Hermes orange `#F37021` (the app's one accent); the
  second stripe tone is the ink at 55% like hoon-ticket's ticket lines. Only these two colours; no white, no gradient.
- **Large:** `brand/logo.svg` (512, rounded). **Small (16-36px):** `icon.svg` = `brand/icon-small.svg` — four scallops,
  no stripes or windows; the header avatar and the tab use it. **Full bleed:** `brand/icon-square.svg` for iOS and
  maskable (the mark stays inside the 80% safe zone).
- **Served:** `icon.svg`, `icon-192.png`, `icon-512.png`, `apple-touch-icon.png` in `app/`; the kit serves these instead
  of its drawn bubble when they exist (miniapp.py `own()`), and the manifest's theme colour turns orange.
