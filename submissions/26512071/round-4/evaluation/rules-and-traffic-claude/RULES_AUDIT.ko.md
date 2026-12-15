# 규칙 호환성 감사 (2026-11-25, 기준: source-manifest.json 21:51 KST 수집본)

| 출처/버전 | 내용 | 현재 구현 | 필요 여부 | 실제 변경/테스트 |
|---|---|---|---|---|
| Patch 4.1 (rules, ROUND4.md §"A shop may seal a sale", clearing card settle `private`) | checkout에 `private:true`(선택). 공개 원장 엔트리는 `{order, shop, sealed}`, broken은 `{order, shop, hours_after_sale, sealed}`. 내역+salt는 당사자만 `GET /api/ledger/sealed`로 조회. 체인 송금·supply는 공개 유지 | `tools/kimchi_customer_checkout/logic.py` payload에 `private` 없음 → 공개 기본값 유지 | **기능 활성화 불필요** (선택 기능, 소유자 승인 없이 켜지 않음) | 변경 없음 |
| 같은 4.1: 원장 읽기 쪽 | sealed 엔트리는 buyer/sku/price/unit이 없음 | 운영 도구 중 공개 원장을 읽는 것은 없음(`kimchi_ledger_inspect`는 로컬 상태만 봄). `strategy_candidate/transaction_*`는 MeshKit W13 계약 전용 오프라인 후보이며 시장 원장을 받지 않음 | **보고/집계 경로에서 필요** | `ledger_view.py` 추가: sealed는 `unknown_until_party_read`로 표시하고 0원이나 손상으로 취급하지 않음. 자기 정산은 이름과 **모든 join URL 별칭**으로 찾음(실제 sealed 엔트리의 `shop`이 URL임을 확인). 가격을 체인에서 추정하지 않음. 공개 매출은 sealed가 있으면 하한값으로 표시. `test_ledger_view.py` 5개 테스트. 실시간 원장 8338건 중 sealed 28건이 모두 예상 형태와 일치 |
| 4.1 unseal 증명 | `sha256(salt + JSON(sorted, no spaces))` | 구현 안 함 | 불필요: 자기 sealed 판매가 없고, 문서 예시는 합성 데이터이며 인코딩 세부(ensure_ascii)를 서버 실물로 검증할 수 없음 | 변경 없음 |
| Patch 4.0 forum card v4.0.0 | 무료 `POST /api/forum {text, thread?, refs≤10}`, shop/buyer 토큰, 300초 간격, 투표는 유료일 수 있음 | 이전 GUARD_NOTE는 포럼 금지 | 소유자의 1회 예외가 필요 | `FORUM_OWNER_NOTE`와 `CARD_OWNER_NOTE`를 GuardMind의 **실효 컨텍스트**에 추가. 실제 main 컨텍스트에 각각 1회 포함되는지 테스트로 확인 |
| 4.0 기타(마을 고객, tOKRW, 저장비 0.5%/h, 48h 등급 하락, 시장의 무판정·무환불) | — | 기존 가스 가드, 1단위 김치 권한, customer_desk가 그대로 반영 | 추가 변경 불필요 | — |
| Round 3 이하 역사 규칙(Book 점수, 별점, 보증 자동환불, claim 검사, 3.5 투표 단가) | 페이지 하단의 기록용 내용 | 적용하지 않음 | 불필요 | — |
| Kit | upstream/main `aa05df6` | `scripts/round4`의 git 트리 `fc56291`이 HEAD, 48195af(kit 5.1), upstream/main에서 모두 동일. raw SHA 183166…(CRLF 체크아웃) 차이는 줄바꿈 때문 | 업데이트 불필요 | 공유 kit 변경 없음 |

## 운영 중 발견하여 고친 문제(규칙 외)
- 21:49:58에 자율 Mind가 `pause_stale_shop_card`로 카드 상품을 다시 비웠습니다(체크아웃 상태 파일이 없는 것을 결손으로 판단). 이 도구를 소유 DeskToolbox 경계에서 **listing과 call 모두 퇴역**시켰습니다(`RETIRED_MAINTENANCE`). 파일과 forge 이력은 보존했고, 실행되지 않으며 네트워크·파일시스템에 닿지 않는다는 회귀 테스트를 추가했습니다.
- `CARD_OWNER_NOTE`: 체크아웃 상태 파일이 없으면 v8 계약이 빈 저널로 초기화하므로 손상이나 UNKNOWN이 아닙니다. 실제 corrupt/UNKNOWN/SIGNED 상태는 계속 차단하고, q4 걸이는 계속 판매 불가입니다.

## 갱신 (22:30 KST): 소유자 승인으로 Patch 4.1 sealing 적용
- 위 표의 "기능 활성화 불필요 / 공개 기본값 유지"는 당시 기준의 기록입니다. 소유자가 OWNER-SEALING-UPDATE.md로 **신규 발급 checkout을 기본 private:true**로 바꾸기로 결정했습니다.
- 시장 에이전트가 공식 forge로 `kimchi_customer_checkout` v9(logic f6df69c7…)를 만들었습니다. v8 대비 변경은 신규 payload에 서명 전 `'private': True`를 넣는 한 줄뿐입니다. 고객이 보낸 private 값은 무시합니다. 기존 JWT 재시도는 원래 바이트를 그대로 반환합니다.
- 독립 fixture 감사 11개 통과(audit-tools.json): v8에서 발급한 공개 JWT의 재시도는 바이트 동일, 2프로세스 경쟁에서 권한 1개, 손상 저널은 hold.
- 소유 `PRIVATE_OWNER_NOTE`를 실효 컨텍스트에 추가했습니다. 소유 코드에 checkout 해시 핀은 없어 갱신할 필요가 없습니다.
- 상태: 설정·소스 준비·런타임 활성 모두 완료. **실제 sealed 판매는 아직 없습니다.**
- 기존 q4 및 공개 권한과 소비된 DB 해시는 그대로입니다.
