# 응답 제한 출처와 서버 조립 예산 수정

2026-12-03 11:29 KST에 릴리스 `b30c359b9d35b1c5045fcaf27ad3d848b6bd49d78e2a6ceb23e5c6c6eeb110a4`를 적용했다.

## 10:49 실제 문의 원인

재고 준비3.422초, 모델 허용16.576초, 모델 대기16.577초 후 TimeoutError로 끝났다. 모델이 품목을 선택하기 전 중단됐으므로 품절이나 적합 후보 없음의 증거가 아니다. 이전 버전의 총40초에서 전달5초·실행15초·준비3.422초를 빼면 모델16.578초가 된다.

이 제한은 운영 HOST에서 정한 값이다. 공식 SDK Model.complete 기본180초와 socket60초는 별도이고, 우리 호출이 더 짧은 timeout을 전달한다. 공식 ROUND4.md의80초는 직접 처리 도구가 없거나 defer되어 다음 agent turn을 기다리는 경로의 설명이다. 모든 직접 도구 응답의 공통80초 SLA로 해석하지 않는다.

## 앞선 적용의 누락과 검증 공백

앞선81e3515 배포에서 managed runtime의 요청 예산을55초로 바꿨지만 front/run_front_edge.py의 EdgeBudgetBroker가 kwargs.update(seconds=40,model_seconds=30,max_steps=1)로 다시 덮어썼다. 생수 합성 수업 모델 검사는 Broker를 직접 구성했으므로 조립 단계의 덮어쓰기를 지나지 않았다. 앞선 ASGI 검사는 조립을 거쳤지만 유효 시간 예산을 검사하지 않았다. 따라서 앞선 안내의 '운영 예산55초 적용'은 실제와 달랐다. 이전 실패 자료와 문서를 지우지 않고 이 정정 기록을 남긴다.

## 수정과 실제 경로 검사

실제 assembler도55초로 맞췄다. 총55초/전달 여유5초/내부 작업50초이며 모델은 최대30초, native 검증용15초를 확보한다. 준비가5초를 넘으면 모델 예산을 줄인다. 실제 받아들인 request_budget_seconds를 decision_metrics에 추가해 다음 실문의에서 내부 예산을 확인할 수 있다. 모델 호출 수1회·출력1200토큰·도구·비용·서명 정책은 그대로다.

최종 동결본의 실제 assemble()로 SDK ASGI 요청을 처리하면서 EdgeBudgetBroker가 덮어쓴 뒤의 Broker 인자를 검사하도록 회귀 검사를 추가했다. 같은 검사에서 이전 동결본은 세 요청 모두40초로 확인되어 실패했고, 새 동결본은 세 요청 모두55초·모델30초·max_steps1로 통과했다. 최종 격리 ASGI3통과/기존 미지원1기대실패, HOST89통과/ASGI1별도 제외다. 고정 응답의 배선 검사이며 새 수업 모델 의미·속도 검사를 했다고 주장하지 않는다.

초기 orchestration gate는 오류가 외부 console에 있을 것으로 기대해 실패했다. SDK가 내부 기록에 오류를 담으므로 실제 기록된 budget 인자40/55 및 이전 실패/새 통과 결과로 대조했다. 그 실행 원형도 runtime에 보존했다.

## 보존과 적용 후 확인

GetTask142/142, DB·핵심8/회복3 장부·서명계약12/미정산7·지갑·재고·매입·native·정책을 보존했다. 같은 engine 포트만 교체했다. 새 타이머·지갑·금융 호출0이다. 11:30 KST 실행 중인 서비스가 새 릴리스를 가리키고 공개 카드HTTP200·자동 재시작0을 확인했다. 적용 후 실제 문의0/신규 정산0으로 고객 전환 효과는 미확인이다. 모델30초 초과 위험은 계속 남는다.

소스는 src/r4_operator_host/front/run_front_edge.py, 예산 기록은 conditional_checkout_host.py다. 실행 경로 검사는 tests/host_front/catalogue_asgi_support.py, 배포 명세는 deploy/release_specs/water-budget-assembly-v1.json이다. 안전 증거는 evidence/20261203-response-budget, 원형은 비공개 runtime/water-budget-assembly-20261203에 있다.
