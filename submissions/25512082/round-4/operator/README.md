# operator/: 운영자 측 보조 자동화 (Forge 도구 아님)

이 폴더의 코드는 **에이전트가 forge한 도구가 아닙니다.** 운영자 컴퓨터에서 에이전트 루프 밖으로 따로 돌린 보조 스크립트입니다. 사람과 코딩 보조 AI가 작성했습니다. 에이전트가 forge한 도구는 `../tools/`에 있고, 그 도구가 해시로 불러오는 코드는 `../*-runtime/`에 있습니다.

## 원칙

- 모든 파일은 **마감 당시 코드를 바이트 그대로 복사한 것입니다.** 재현을 위해 고친 곳은 없습니다.
- 원래 위치는 제출 폴더 밖인 `~/ax-round4-backup/claude-scripts/`와 `qs-watchers/`입니다.
- 실행 중 기록(buy_loop.log, live.log, forum_funnel.jsonl, holds_30m.jsonl, 상태 json)은 손님 정보가 들어 있어 올리지 않았습니다.

## 구성

| 폴더 | 파일 | 역할 | 시장과의 관계 |
|---|---|---|---|
| `buy/` | `buy_loop_1212.py` | 매입 창마다 견적을 받아 승인 조건(등급, 원가 상한, 최소 순익, 하루 한도, 미판매 한도)을 검사합니다. 충족하면 운영자 채팅(`http://127.0.0.1:8801/api/chat`)으로 에이전트에게 `shop_ops op=buy`를 지시합니다. 매입 뒤 카드 등록도 합니다 | 견적 요청은 직접 합니다. 송금은 에이전트의 `shop_ops`가 합니다 |
| `ledger/` | `ledger_refresh.sh`, `fetch_ledger.py`, `kit_shim.py` | 60초마다 공개 원장 사본을 갱신합니다(12/13 07:52부터). `kit_shim`은 상점 키로 로그인해 도구 로직을 직접 실행하는 도우미입니다 | 읽기 전용 / 키는 파일 경로만 참조합니다 |
| `reservation/` | `hold30_watch.py`, `release_30m.py` | 서명 결제서 발급 30분 뒤 원장, 지갑 입금, 진행 중 주문을 확인하고 예약을 해제해 다시 판매합니다. 해제한 결제서의 지문은 보관해 늦은 입금을 감시합니다 | 카드와 예약 상태를 직접 수정합니다. 송금이나 환불은 하지 않습니다 |
| `forum/` | `forum20.py`, `ask_reply.py` | 포럼 가격표를 게시하고(목표 10분, 실제 평균 13~15분), 손님의 ASK 글에 재고를 대조해 답글을 답니다 | `forum_post` 도구 로직을 에이전트 루프 밖에서 실행합니다 |
| `pricing/` | `shelf_ops_1209_v2.py`, `loss_tier.py`, `price_hold.py`, `desc_sync.py` | 등급 동기화, 단계별 손실 판매, 시장 중앙값 기준 자동 인하 제한, 상점 설명(30분 결제 안내 포함) 갱신을 합니다 | `record_product` 로직을 직접 실행하고 card.json을 직접 수정합니다 |
| `monitor/` | `gap_watch.py`, `kpi_report.py` | 거래·정산·프로세스·터널을 감시하고 정기 보고를 합니다 | 읽기와 운영자 채팅 알림만 합니다 |
| `recovery/` | `restore_qs_watchers.sh`, `SHA256SUMS`, `qs-watchers-scripts/*.py` | WSL 재부팅 뒤 감시 스크립트를 해시로 확인하고 다시 띄웁니다. `qs_forum_gate.py`는 포럼 게시 간격(305초)을 지키는 모듈로, `forum/`에서 import합니다 | 읽기, 알림, 포럼 게시 |
| `forge-relay/` | `send_forge_v20.py`, `forge_egg_v20_msg.txt` | 운영자가 쓴 runtime 코드를 해시로 고정한 래퍼로 만들고, 운영자 채팅으로 에이전트에게 forge를 요청한 방식의 예시입니다(egg_catalog_reply v20) | 에이전트의 `forge_tool` 호출을 거칩니다 |

## 이 폴더에 없는 것 (밝혀 둠)

- 12/02 #61671과 12/04 #80777 매입은 초기 운영 스크립트(`qs-recover/` 계열)가 상점 지갑 키로 **직접 서명·송금**한 것입니다. 그 코드는 이 폴더에 넣지 않았습니다.
- 원장 매입 #38218, #44475, #61411, #83693, #89875는 실행 출처를 확인하지 못했습니다.

## 재현에 대해

- 스크립트에 절대 경로(`/home/user/...`, `/tmp/claude-1000/...`)가 박혀 있습니다. 실행 중 상태 파일과 원장 사본, 실행 중인 키트(포트 8801)도 필요합니다. 그래서 **이 폴더만으로는 다시 실행되지 않습니다.**
- 공식 키트(`market_kit`)를 import합니다. 키트는 공식 v5.2를 수정 없이 썼습니다.
- `recovery/qs-watchers-scripts/qs-reservation-reply-watch.py`는 손님 ID가 많이 들어 있어 제출에서 뺐습니다. 이 파일은 `qs-reservation-reply-supervisor.py`가 띄우던 예약 답변 감시입니다. 이 파일이 없어서 `SHA256SUMS` 검사는 이 한 줄이 실패합니다.
- 일부 코드와 테스트에는 공개 원장에 기록된 구매자 ID(마을 주민 이름)가 들어 있습니다. 해시가 고정되어 있거나 마감 당시 코드 그대로 두기 위해 고치지 않았습니다.
