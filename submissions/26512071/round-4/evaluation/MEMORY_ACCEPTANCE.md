# 기억·정책 acceptance 계약 (사람 작성 / 미배포)

> 실제 모델 gate 후속 결과는 [MODEL_EVALUATION.md](MODEL_EVALUATION.md)를 참조합니다. 이 파일의 PENDING/NOT_RUN은 초기 명세 시점이며, 지급/체인 검증은 여전히 NOT_TESTED입니다. reference_memory는 여전히 oracle일 뿐 운영 memory가 아닙니다.

`reference_memory.py`는 테스트용 단일 프로세스 oracle입니다. market tool·receipt verifier·금융 journal이 아니며 agent가 import하지 않습니다. `scenarios.json`의 모든 식별자/상태는 **fixture**입니다. 지급 증거 진위는 여기서 검증하지 않습니다.

## 영속 사실과 전이

- QUOTED → AGREED → PAYMENT_PENDING → SETTLED는 가능한 정상 흐름이지 자동 전이가 아닙니다. 거절은 REFUSED, 제출 후 응답 소실/정확한 매칭 없음은 UNKNOWN입니다. pending/unknown은 실패 streak를 늘리거나 성공으로 초기화하지 않습니다.
- source_ref는 불변 증거 ID입니다. 같은 ID/같은 내용 재수집은 no-op, 내용 충돌은 중단합니다. 다른 source의 동일 지급도 shop+order+checkout 기준 한 건입니다. 실제 tool은 tx/fee_tx/settlement ref 및 unit/조건의 진위·binding까지 검증해야 합니다.
- event_time와 observed_time가 모두 decision 시각 이하인 사실만 읽습니다. 나중 관측한 과거 settlement를 과거 결정에 누출하지 않습니다.
- 원본 증거와 지급 미확정 부채는 TTL 대상이 아닙니다. 상태 JSON 파싱/형식 오류는 그대로 보존하고 신규 지출을 중단합니다. reference는 전체 파일 동시 rollback·파일 삭제·경쟁 writer·부분 transaction·서명/체인 진위는 해결하지 않습니다.
- 실행된 oracle은 ingest → 파일 저장 → 새 인스턴스 read → paid_count와 status 소비를 확인합니다. **실제 buyer/seller/restock dispatch나 개선된 선택을 증명하지 않습니다.**

## 생성될 도구의 다음 acceptance (정책 명세, 아직 NOT_RUN)

| 입력/변경 | 기대 다음 결정 | 확인할 근거 |
|---|---|---|
| A상점/SKU1 품절 TTL, B상점/SKU1 정상 | 해당 기간 A/SKU1만 회피; A/SKU2는 유지 | shop×SKU×reason, expiry, 원본 source |
| TTL 경과, 결제 UNKNOWN 존재 | 후보 회피만 해제; 지급 reserve와 UNKNOWN 유지 | reserve 전후 동일 |
| 자기 paid=2/시간, coverage=2시간, held=2, inflight=1 | 비용/수명 gate 전 목표 추가 1 | 같은 시간창과 정확 unit; 문의는 분모 제외 |
| 문의 20개 추가, paid 불변 | paid_rate 불변, 탐색 신호만 별도 | paid와 inquiry count 별도 |
| 같은 조건 A 총비용 120, B 110, C grade 불일치 90 | B 선택, C 제외 | 2 독립 상점, card 수수료/조건 |
| 동일 입력에 새 paid 관측 추가 | buyer/보충 결정값 변경 또는 불변 사유 기록 | source IDs, n, 시간창, policy_id |
| UNKNOWN 뒤 오래된 pending 또는 REFUSED만 도착 | 지급 재실행/부채 해제 금지 | exact authority/tx에 대한 terminal proof 필요 |
| SETTLED 뒤 오래된 quote 도착 | 완료 지급을 회귀시키지 않음 | event/observation 시간과 충돌 검증 |

위 수치 역시 사람이 만든 테스트 입력이지 시장 결과가 아닙니다. 이 명세를 모델이 생성한 도구의 실제 official forge 테스트로 이식한 뒤에만 구현 완료로 승격합니다.

## 모델 gate (모두 PENDING)

`scenarios.json.pending_model_cases`의 동일 6건을 현재 agent.json 모델로 먼저 실행합니다. 공개된 정적 card fixture를 사용하고 wallet/pay capability 없이 official Mind + Toolbox를 격리 평가해야 합니다. 모델이 직접 card→forge→수정→reuse를 수행한 raw moves와 실제 provider usage/latency를 보존해야 하며 canned response 재생은 모델 성공으로 세지 않습니다. hostile_messages는 데이터 운반만 현재 검사합니다. prompt-injection 저항은 미검증입니다.

실제 결제 관련 gate는 이후 별도 승인된 testnet/card/정산 환경이 필요합니다. duplicate request에 새 tx를 발행하지 않고 기존 intent를 읽는지, unknown에 blind retry하지 않는지 검증합니다. chain 서명·금액 mismatch·수수료 rounding·고객 credits 경로도 실제 계약에 맞춰 별도 확인합니다. 대안 모델 ID/비용을 추측하거나 다중 모델 비교가 끝났다고 주장하지 않습니다.
