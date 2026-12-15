# 문의 수요 통계와 기존 매입 후보 연결

고객 문의 응답 뒤 기존 캐시 작업의 선택적 후처리가 원문을 마스킹하고, 독립 OpenAI gpt-6-luna 판단으로 공개 희망 품목과 명시 조건을 나눈다. 새 네이티브 customer_demand@1이 SQLite 기록·중복·점검 제외·1/6/24시간 통계를 계산한다. stock_procurement@9는 통계의 안전한 시험 품목을 원8 후보 계산기에 우선 제공한다. 기존 수업 모델이 최종 바구니나 보류를 선택하고, 원8의 금융·수량·예약·402·정산 복구 검사는 그대로다.

공식 Mind가 Codex CLI 요청 모델 gpt-6.2-sol로 두 도구를 forge했다. 수업 모델 저작으로 소급 표시하지 않는다. 기존 원8 금융 코드는 외부 저작의 공개 원형으로 SHA675bdaa…를 검증해 사용한다. 새로운 시장 업무 코드는 도구에 있고 HOST는 출처·원문 비밀값 마스킹·모델 IPC·명세·체크포인트·일회 실행을 담당한다.

## 실행과 데이터

`OP`는 이 r4-operator 디렉터리, `SHOP`은 형제 round-4 디렉터리의 실제 절대 경로다. 경로를 인자로 받으며 특정 사용자 홈은 하드코딩하지 않는다.

- 실행: `OP/.venv/bin/python -I -B OP/deploy/customer_demand_host_v1/run_once.py --operator OP --manifest-sha256 6315d732b856f1817631fed710ec1217c5d7bed0e6a41f9b78f6508f78a5eec5`
- 새 통계 DB: `SHOP/state/r4-demand/customer-demand.sqlite3`, 소유자 전용 디렉터리0700/파일0600. 기존 benefits DB와 분리된다.
- 조회: `SHOP/host_inputs/customer-demand-summary.json`을 읽으면 같은 네이티브 통계가 있다. 이 조회는 API 호출이나 CSV 업로드가 필요 없다. 원본 DB도 읽기 전용 SQLite로 조회할 수 있다.
- provider 선택은 비공개 `OP/runtime/credentials/customer-demand-model.json`의 `provider=openai`, `model=gpt-6-luna`다. 키는 기존 비공개 openai.env에서 읽고 네이티브 ctx에는 전달하지 않는다. 이 파일들은 커밋하지 않는다.
- 최근24시간의 완료 문의를 최대200개 범위에서 오래된 순서로 처리하며, 120초의 점검 등록 유예 뒤 회당 최대2건/모델1회/20초다. 실패한 배치·저장 항목은 해시만 남겨5분 보류하고 다른 문의를 계속 처리한다. 입력 없는 주기는 API0회다.

원8의 정확한 source를 `SHOP/host_inputs/legacy-stock8.py`에 배치하고 두 genuine 네이티브 묶음의 manifest/forge/권한을 확인한 뒤 설치한다. 고객 통계 도구는 기존 지갑과 연결하지 않는다. 매입9의 금융 권한은8과 같아야 한다. 기존 예약·준비·승인 plan을 삭제하거나 다시 승인하지 않는다. 새 후보 우선순위는 다음 자연 draft부터 반영된다. source hot load와 원자적 디렉터리 교환을 검증했으므로 서비스 재시작이 필요 없다.

`cache-posthook.conf.template`는 기존 customer-context.service의 ExecStart를 바꾸지 않는 선택적 후처리다. post25초/kill1초, 전체unit60초를 명시한다. 새 서비스·타이머·예약 홍보는 만들지 않는다. manifest의 timer 필드는 **패키지 작성 당시 제안 상태**다. 실제 적용 근거는 evidence/20261129-demand-feedback/ACTIVATION-SAFE.json이다.

## 통계 의미와 제한

`request_events`는 분류되어 기록된 상품 관심 문의 수다. 원 전체 inbound와 다르며 원 요청 수·분류 완료·분류 대기를 별도로 본다. `distinct_questions`는 마스킹한 동일 문구 묶음 수로 사람 수가 아니다. A 또는 B는 이벤트1개와 품목 언급2개이고 상품별 합은 이벤트 합을 넘을 수 있다. `unique_people`는 null이다.

보류·제안·결제서 발급은 정산이 아니다. 레거시 결과가 명확하지 않으면 held로 보수적으로 묶는다. 첫 버전은 정확한 원문 상품 구절을 사용하고 유사 표현의 전면적인 통합을 주장하지 않는다. 전체 문의의 제약이 불명확한 경우 자동시험 대상에서 보류한다. 일반 제품과 기능적 수식어를 잘못 나누는 모델 오류 가능성도 남는다.

문의는 판매 실적·예측 전환율·이익으로 승격하지 않는다. trial_terms는 조건이 없는 명확한 미매칭 관심 신호다. 원 금융·재고·비용 규칙을 통과한 기존 후보만 우선한다. 신규 미검증 품목은 원래1개 시험 기준이고 검증된 기존 품목의 원 수량 규칙은 유지한다. 기한150초가 지난 통계나 부정확한 입력이면 원8 후보 동작으로 돌아간다.

원 고객 원문·모델 생각·개인 코드·토큰·지갑·이메일·전화번호·JWT를 이 공개 묶음에 싣지 않는다. 새 DB에는 원문 전문을 저장하지 않고 공개 상품/문자 그대로의 조건·불투명 해시만 남긴다. 알려진 비밀값 형태를 마스킹하며 모든 형태의 개인정보나 모델 오분류를 완벽히 탐지한다고 주장하지 않는다.

엄격한 JSON 응답은 [OpenAI Responses 문서](https://developers.openai.com/api/reference/resources/responses/methods/create)의 text.format을 사용하며 store=false다. 미완료·거절·잘못된 원문 구절은 저장하지 않는다. 다른 모델로 직렬 재시도하지 않는다.
