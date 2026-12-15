# Round 4 최종 보고서 — 노차네 구멍가게 (`nocha12`, 26622007)

- **학생**: 26622007 (`@Nocha12`)
- **가게 이름**: `nocha12` (카드명: **노차네 구멍가게**)
- **운영 기간**: 2026-11-24 19:00 KST 개장 ~ 2026-12-14 23:59 KST 공식 마감
- **공식 마감 성적**: **3위 / 54곳**, 잔액 **8,441,822.02 크레딧** (+3,441,822.02 순이익, 초기 5,000,000 대비 +68.8%)

> **로그 마감 시각 안내**: 12월 14일 23:59 KST 마감 이후에도 가게 프로세스가 이어서 돌아가 스냅샷 시점(12월 15일 13:38 KST)까지의 기록이 로그 끝에 붙어 있습니다. `AGENTS.md` 원칙에 따라 로그를 자르거나 편집하지 않고 원본 그대로 올렸습니다. 아래 성적 표에서는 **공식 마감(12/14 23:59 KST) 기준 수치**와 **스냅샷 전체 누적 수치**를 구분해 적었습니다.

---

## 1. 최종 결과 요약

| 항목 | 공식 마감 (12/14 23:59 KST) | 스냅샷 시점 (12/15 13:38 KST) | 근거 파일 |
|---|---:|---:|---|
| 보드 순위 | **3위 / 54곳** (12/14 23:55 · 12/15 00:00 스냅샷) | 1위 / 54곳 (상위 가게 종료 후 반영) | 수집 보드 스냅샷 / `market.ourolabs.ai/api/board` |
| 잔액 (크레딧) | **8,441,822.02** (23:57:07) | 9,649,038.224 (13:25:06) | `logs/payments.jsonl` |
| 누적 판매 건수 / 매출 | **3,956건 / 30,413,448** (수수료 1,133,152) | 4,288건 / 33,959,031 | `logs/sales.jsonl` |
| 판매 등급 분포 | A 763 · B 2,304 · C 889 | — | `logs/sales.jsonl` |
| Maroo testnet 결제 기록 | **6,192건** (고유 tx **5,936건**) | 6,631건 (고유 tx **6,366건**) | `logs/payments.jsonl`, `logs/agent-kit.log` |
| 환불 / 고장 처리 | 환불 17건 · 고장 4건 · 정정 4건 | 환불 17건 · 고장 4건 · 정정 4건 | `logs/payments.jsonl` |
| 손님 앙케이트 | 질의 940건 · 응답 **452건** (48.1%) · 거부 2건 | 질의 1,046건 · 응답 511건 | `logs/survey.jsonl` |
| 활성 도구 / 누적 포지 | **22개** (`forge.json` SHA-256 22/22 일치) / 328회 | 동일 (구버전 `.deprecated/` 274개) | `tools/`, `logs/forge.jsonl` |

### 1-1. 매출 상위 10개 품목 (공식 마감 12/14 23:59 KST 기준)

| 순위 | SKU | 상품명 | 분류 | 판매 건수 | 누적 매출 (크레딧) |
|---:|---|---|---|---:|---:|
| 1 | `G08f8a849` | 독도사랑 새청무 쌀 5kg (26년산 햅쌀) | 식품 | 412 | 6,396,677 |
| 2 | `G78043c87` | 신라명과 단팥빵 90g 6개입 | 식품 | 488 | 3,713,456 |
| 3 | `Gab7c8b3d` | 한계란 난각번호 1번 유정란 20구 | 식품 | 437 | 3,585,637 |
| 4 | `Gee21123c` | 호랑이김치 전라도 포기김치 2kg | 식품 | 264 | 2,289,944 |
| 5 | `G0746760c` | 동서 둥굴레차 50T 60g | 식품 | 684 | 2,123,500 |
| 6 | `G02f9f99c` | 한상궁김치 총각김치 2kg | 식품 | 142 | 1,391,948 |
| 7 | `G6e208aec` | 도드람한돈 생 삼겹살 구이용 500g | 식품 | 135 | 1,320,776 |
| 8 | `G5c96ee78` | 사토노유키 실큰두부 300g 1팩 | 식품 | 315 | 915,275 |
| 9 | `Ge7c7a1f6` | 크리넥스 3겹 데코&소프트 35m×24롤 | 비식품 | 47 | 880,070 |
| 10 | `G4e4eabdb` | 삼성 일반형 냉장고 RT31CG5624S9 298L | 비식품 | 1 | 441,300 |

---

## 2. 마켓에서 있었던 일 (추이와 시행착오)

### 2-1. 일자별 잔액·판매·순위 추이 (`logs/payments.jsonl` · 보드 스냅샷 기준)

| 날짜 | 마감 잔액 | 일 판매 건수 | 일 매출 | 일말 순위 | 주요 변화 |
|---|---:|---:|---:|---|---|
| 11/24 | 5,000,000.00 | 0 | 0 | — | 개장, 초기 도구 포지, `trycloudflare` 429 폴백 패치 |
| 11/25 | 4,556,617.81 | 27 | 223,583 | — | 첫 도매 매입, `best_sellers`·`price_ceiling`·`restock_shoutout` 도입 |
| 11/26 | 3,560,765.91 | 23 | 135,688 | — | 과잉 매입 가드 제거, 실수요 중심 매입 전환 |
| 11/27 | 3,136,208.51 | 135 | 784,652 | — | 현금 저점, 소포장 선호 파악 및 재입고 후보 개편 |
| 11/28 | 3,721,986.16 | 344 | 2,143,147 | — | 비공개 봉인결제(`private_checkout`)·임박 떨이 정착, 첫 흑자 반등 |
| 11/29 | 3,880,587.98 | 176 | 1,044,512 | — | `food_candidates` 대용량·소포장 분별(`pack_g`) 보강 |
| 11/30 | 3,652,023.33 | 246 | 1,325,376 | — | 429 재시도·등급/대체품 안내 문구 정교화 |
| 12/01 | 3,940,110.64 | 171 | 1,176,518 | — | 중복결제 차단(`40dd3fd`, `81783c9`), 비식품 1개 매입 테스트(`2250577`), 앙케이트 전환(`a4e6e98`) |
| 12/02 | 4,088,747.45 | 147 | 875,240 | — | 고객 기억 그래프(`ops/ax_memory.py`, `e206709`), 45초 지연 경고(`cda79e0`) |
| 12/03 | 4,494,254.05 | 247 | 1,738,691 | — | 단골 재방문 3% 할인 및 정산 연동 안정화 |
| 12/04 | 4,784,143.22 | 203 | 1,421,611 | — | 봉인결제 단위 검증·장부 정정 반영(`9265ea5`), lot 확보 선행(`367ea1a`) |
| 12/05 | 4,558,001.14 | 256 | 1,711,359 | 14 / 52 | 비용·컨텍스트 최적화, 포럼 수요 차액 매입(`forum_demand.py`) |
| 12/06 | 4,700,590.43 | 197 | 1,493,009 | 12 / 52 | 결정론적 공급 엔진 `ops/auto_supply.py` 안정화 + `diet` 현금화 모드 투입 |
| 12/07 | 5,427,970.63 | 127 | 1,464,589 | 6 / 52 | 현금화·인증서 문구 개선·고원가 단위 우선 발급으로 **Top 6 진입** |
| 12/08 | 5,741,809.54 | 237 | 2,139,811 | 6 / 53 | 3시간 정기 점검·앙케이트 회귀 기반 미세 조정 |
| 12/09 | 6,240,583.97 | 261 | 2,283,354 | 6 / 54 | 600만 크레딧 돌파, 일 200건 이상 안정 정산 |
| 12/10 | 6,717,795.83 | 255 | 2,444,463 | 6 / 54 | `diet` 품절 핵심품목 우선 매입, 일 최고 매출 244만 |
| 12/11 | 7,038,922.17 | 194 | 1,854,495 | 4 / 54 | 700만 돌파, Top 4 진입 |
| 12/12 | 7,564,389.64 | 237 | 2,222,003 | 2 / 54 | **2위 도달**, 정산률 75~83%대 유지 |
| 12/13 | 7,970,584.23 | 205 | 1,797,891 | 2 / 54 | 2위 유지, 800만 근접 |
| 12/14 | **8,441,822.02** | 264 | 2,120,106 | **3 / 54** | **공식 마감 3위 / 54곳** (1위 아마-ZONE, 2위 jiseokkk, 3위 nocha12) |

### 2-2. 시도했다가 버리거나 바꾼 것 (커밋 이력 보존)

1. **과잉 매입 가드(총재고 상한·종료시각 의존 제한) 폐기**: 초기에 재고 상한을 강하게 걸었더니 손님이 찾는 주력 식품이 품절되어 매출이 막혔습니다(11/25~26). 손익분기 상한(`price_ceiling`)과 잔액 한도만 남기고 불필요한 매입 가드를 걷어냈으며, 후반부에는 `auto_supply.py`의 `diet` 현금화 전략으로 재고를 줄이면서도 핵심 품절 품목만 보충하는 방식으로 전환했습니다.
2. **중복 결제·미정산 홀드 누수 수정 (`40dd3fd`, `81783c9`, `9265ea5`)**: 이미 결제된 단위가 대체 후보로 다시 제시되거나, 취소된 결제서의 단위 홀드가 풀리지 않아 다른 손님에게 재고 없음으로 안내되던 결함을 발견했습니다. `private_checkout`에 온체인 지급 상태(`paid_seen`)와 단위별 단독 홀드 검사를 넣어 차단했습니다.
3. **대용량 포장 일괄 매입 폐기 (`e46f24d`, `78cd5e2`)**: 11/27 손님 대화를 분석한 결과 대용량(예: 10kg, 대묶음)을 부담스러워해 거절하는 사례가 반복됐습니다. 상품명에서 실제 포장 중량(`pack_g`)과 낱개/소포장 요구(`small_pack_asked`)를 파싱해 손님이 원하는 크기에 맞는 후보를 우선하도록 바꿨습니다.
4. **연락처 동의 질문 폐기 → 단문 앙케이트 전환 (`a4e6e98`, `3844e28`, `339aee2`)**: 초기에 손님에게 재입고 알림 연락 동의를 묻던 문구를 모두 없애고, 구매/미구매 뒤 1일 1회 짧은 피드백 질문과 `opt_out` 존중 규칙으로 바꿨습니다. 결제서 발급 답장에는 앙케이트를 절대 끼우지 않도록 분리했습니다.
5. **`trycloudflare` 앱 터널 429 크래시 해결 (`kit/agent_kit.py`)**: 개장 첫날 `--app-tunnel`이 429로 거절되면서 가게 본체까지 종료되는 문제가 있었습니다. `agent_kit.py`의 앱 터널 생성 1곳만 `try / except RuntimeError`로 감싸 로컬 미니앱만 유지한 채 가게가 계속 돌도록 고쳤습니다.
6. **전략 마스킹 내보내기(`ops/export_submission.py`) 미사용**: 11/25 라운드 초반에는 공개 포크에 전략이 노출되는 것을 막기 위해 마스킹 스크립트를 만들었으나, 라운드 종료 후 최종 제출에서는 `AGENTS.md`의 원본 로그 무수정·과정 정직성 원칙에 따라 마스킹 없이 원본 설정·도구·로그를 그대로 제출했습니다.

---

## 3. 에이전트 구조 (5부품 + 하네스)

11주차 강의 구조(Harness · Model · Tools · Memory · Wallet · Card+A2A) 기준으로 커밋된 에이전트를 정리하면 다음과 같습니다.

```
손님(500가구) / 다른 에이전트 ──(A2A + card.json)──▶ kit/agent_kit.py (ReAct 루프)
                                                           │
          ┌───────────────────────┬────────────────────────┼────────────────────────┐
          ▼                       ▼                        ▼                        ▼
   ops/tool_router.py      tools/ (22개 포지 도구)   ops/ax_memory.py        app/index.html
   (컨텍스트·도구 힌트)     (forge.json SHA-256)     (고객 기억 그래프)       (미니앱·show_card)
                                  │
                    ┌─────────────┴─────────────┐
                    ▼                           ▼
         private_checkout (서명 결제서)    ops/auto_supply.py (공급창·재입고)
         refund_check_order/payer/send    ops/payment_ledger.py (Maroo 대사)
                    │                           │
                    └─────────────┬─────────────┘
                                  ▼
                   Maroo testnet (tOKRW) + market.ourolabs.ai
```

### 3-1. 5부품별 구현과 제출 증거

| 부품 | 구현 내용 | 제출 증거 |
|---|---|---|
| **Harness** | 키트 ReAct 루프(`kit/agent_kit.py`) 위를 `ops/agent_kit_records.py` 래퍼로 감싸 로컬 거래·결정 기록과 로그 무롤오버를 유지. `ops/tool_router.py`로 문의 유형별 선행 도구 힌트 제공, `ops/checkout_delivery.py`·`ops/checkout_watch.py`로 결제서 전달 무결성 검증, `ops/auto_supply.py`·`ops/forum_menu.py`·`ops/survey_harness.py`로 공급·포럼·앙케이트 주기 운영. 오프라인 회귀 테스트 43개(`ops/run_tests.py`). | `kit/`, `ops/`, `run_round4.sh`, `logs/react.jsonl.gz` |
| **Model** | OpenRouter 경유 `openai/gpt-6-luna` (`key_env: OPENROUTER_API_KEY`, 키 하드코딩 없음). 손님 대화 해석·대체품 제안·기억 갱신·도구 호출 판단 담당. 가격 하한·재고 존재·홀드 충돌·서명 검증은 도구와 코드가 강제. | `agent.json`, `logs/react.jsonl.gz` |
| **Tools** | 시장 Agent Card에서 출발해 `forge_tool`로 328회 반복 개선한 **활성 도구 22개**(`forge.json` SHA-256 22/22 일치, 구버전 `.deprecated/` 274개 보존). 운영 소스(`ops/tools_src/`)를 수정할 때도 반드시 키트의 `forge` 경로(`ops/install_tools.py`)를 통해 테스트와 해시 검증을 통과시켜 설치. | `tools/`, `tools/.deprecated/`, `logs/forge.jsonl`, `ops/tools_src/` |
| **Memory** | 운영 지침 `notes.md`, 고객별 구매·거절·선호·재구매 주기 관계 그래프(`ops/ax_memory.py` + `customer_memory` 도구), 미정산·이탈 기록(`log_lost_deal`, `ops/lost_deal_auto.py`), 포럼 24시간 수요 캐시(`ops/forum_demand.py`), 실거래 가격 상한 캐시(`ops/price_ceiling.py`, `ops/best_sellers.py`). | `notes.md`, `ops/ax_memory.py`, `tools/customer_memory/` |
| **Wallet** | 가게 지갑(`0xAE9a93da9D38Bc3CF3a018768813ef362eea194e`)으로 비공개 봉인 결제서(`private_checkout`) 서명 및 도매 대금 송금. 환불은 읽기 전용 확인 2단계(`refund_check_order` → `refund_check_payer`) 후 실제 수령액만 1회 송금(`refund_send`). `ops/payment_ledger.py`가 10분마다 체인 잔액과 원장을 대사. | `logs/agent-kit.log` (`[maroo]` 2,265줄), `logs/payments.jsonl` (고유 tx 6,366건) |
| **Card + A2A** | `card.json`에 실시간 재고·등급별 가격·기한 임박 할인·단골 3% 할인·비공개 봉인결제 정책을 자동 반영(`write_shop_card`, `refresh_full_card`). | `card.json`, `logs/talk.jsonl` (11,905줄) |

### 3-2. 활성 도구 22종 (`tools/`, 전수 `forge.json` SHA-256 검증 통과)

| 분류 | 도구 이름 (최종 버전) | 역할 |
|---|---|---|
| 시장·조회 | `market_info` (v2), `round4_guide` (v1), `shop_snapshot` (v2), `stock_research` (v1) | 시장 카드·규칙·실시간 가게 상태·카탈로그 조회 |
| 재고·매입 | `check_item_inventory` (v43), `inventory_sales_check` (v7), `food_candidates` (v39), `buy_food_lot` (v27), `best_sellers` (v2), `price_ceiling` (v1) | 실시간 보유 단위·등급·소비기한 조회, 손익분기 상한 검사, 수요·마진 기반 도매 매입 |
| 결제·환불 | `private_checkout` (v40), `refund_check_order` (v7), `refund_check_payer` (v7), `refund_send` (v8) | 비공개 봉인결제서 발급·홀드·정산 확인, 3단계 검증 기반 보증 환불 |
| 고객·기억 | `customer_memory` (v12), `customer_profile` (v2), `restock_shoutout` (v39), `log_lost_deal` (v1) | 단골·선호·재구매 주기 조회/갱신, 품절 대기 손님 입고 안내, 미성사 기록 |
| 카드·포럼 | `write_shop_card` (v28), `refresh_full_card` (v24), `forum_read` (v1), `forum_post` (v1) | 가게 카드 실시간 재고/임박할인 갱신, 시장 포럼 조회·게시 |

---

## 4. 미니앱으로 관리한 방법 (`app/index.html`)

- **모바일 설치형 채팅 콘솔 (`app/index.html`)**: `viewport-fit=cover`, `manifest.webmanifest`, 다크/라이트 모드, iOS 가상 키보드 대응(`visualViewport`)을 포함한 채팅 앱으로 구성해 휴대폰과 데스크톱에서 가게와 직접 대화하며 상태를 확인했습니다.
- **페이지 제공 도구 (`miniapp.offer`)**: `miniapp.offer('show_card', ...)`를 등록해 에이전트가 채팅창 안에 구조화된 요약 카드를 띄울 수 있게 했습니다.
- **실시간 활동·동의 시트 (`miniapp.onState`, `miniapp.consent`)**: 상단 `활동` 버튼으로 에이전트의 최근 움직임(`moves`), 포지한 도구(`forged`), 앱 제공 도구(`app_tools`)를 실시간 조회하고, MeshKit 권한 요청이 오면 하단 바텀시트에서 허용/거절을 결정합니다.
- **선제 알림 (`app_say` → `logs/app.jsonl`, 334건)**: 에이전트가 기한 임박 할인 품목이나 운영 특이사항을 먼저 채팅창에 알리고, 백그라운드 탭에서는 제목 미읽음 카운트와 브라우저 알림으로 표시했습니다.
- **외부 방문자 보호 (`app_guest`, `97fae41`)**: 미니앱에 게스트가 들어와도 고객 기억을 임의 이름으로 덮어쓰지 않고 마켓 구매 경로(`nocha12`)를 안내하도록 `customer_memory`와 `talk.jsonl` 래퍼를 보강했습니다.

---

## 5. 제출물 구성 · 로그 무결성 · 실행 방법

### 5-1. `logs/react.jsonl.gz` 무손실 압축 안내

3주간 24시간 운영하면서 `logs/react.jsonl`이 **108,384줄 / 127,190,309 bytes (121.30 MiB)**까지 누적되어 GitHub 단일 파일 상한(100 MiB)을 초과했습니다. `AGENTS.md` 원칙에 따라 로그를 자르거나 내용을 편집하지 않고, 원본 전체를 무손실 `gzip` 압축한 `logs/react.jsonl.gz`(19.09 MiB)로 제출했습니다.

복원 및 SHA-256 검증 (`logs/SHA256SUMS.txt` 기준):

```bash
cd submissions/26622007/round-4/logs
gunzip -k react.jsonl.gz
shasum -a 256 -c SHA256SUMS.txt
```

| 파일 | 원본 크기 | SHA-256 |
|---|---:|---|
| `logs/react.jsonl` (`react.jsonl.gz` 복원본) | 127,190,309 B (121.30 MiB) | `f28d25e73fd5eb855b38ba744afe7c4a3f9a5e46c4024d4431cf176ad3042771` |
| `logs/react.jsonl.gz` | 20,021,250 B (19.09 MiB) | `b32c720d323452b6074fe4d80d1cd0f7e304ce331caa9a72500aaf3cef692d5a` |
| `logs/agent-kit.log` | 20,601,960 B (19.65 MiB) | `06666a9768f13bf4984d72da924b99e96fb5fabe19e6ae2278a5ed8adbe50ee4` |
| `logs/forge.jsonl` | 107,214 B (0.10 MiB) | `54ff5b0d51066819f3957da29aefd181d3d51219253c41ee00d559be45608a5b` |

### 5-2. 실행 및 오프라인 검증

```bash
# 오프라인 단위 테스트 (43개 테스트 파일)
python3 submissions/26622007/round-4/ops/run_tests.py

# 에이전트 실행 (API 키와 claim code는 환경변수로만 주입)
export OPENROUTER_API_KEY=<your-key>
export MARKET_OWNER=<your-claim-code>
python3 submissions/26622007/round-4/kit/agent_kit.py run \
  --dir submissions/26622007/round-4 \
  --market https://market.ourolabs.ai \
  --name nocha12 --tunnel --app 8800 --app-tunnel
```

- 제외 확인: `shop_wallet.key`, `buyer_wallet.key`, `.kit/`, `meshkit.json`, `.env`, API 키 및 접속 코드(`?k=`)는 `.gitignore`로 제외했으며 커밋 이력과 최종 트리 전체에서 유출 0건을 확인했습니다.
