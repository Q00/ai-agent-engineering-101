# kit/ — 키트를 어떻게 고쳐 썼나

## 요약

공식 Round 4 키트 v5.3(`scripts/round4/`, 커밋 6741d85)의 다섯 파일은 **한 줄도 고치지 않았다**. 대신 `kit_entry.py`가 키트를 불러온 뒤 함수 10곳을 바꿔 끼우고, 키트 옆에 모듈을 더 두었다.

- 바꾼 곳마다 `kit_entry.py` 안에 `# [키트 수정·SUNGJINHO]` 주석을 달았다.
- 공식 키트에 없는 파일은 첫 줄에 `# [SUNGJINHO 추가 파일]`을 적었다.
- 주석은 12/15 제출 때 덧붙였다. 코드는 마감 때 서버에서 돌던 그대로다.

## 폴더 구조

서버의 실행 구조를 그대로 옮겼다(`Dockerfile` 참고). 공식 파일은 빼고 우리가 더한 파일만 넣었다. 컨테이너 안 `/opt/r4/`가 이 `kit/`이고, `/opt/r4/kit/`가 `kit/kit/`다.

| 위치 | 내용 |
|---|---|
| (넣지 않음) `agent_kit.py`, `market_kit.py`, `maroo.py`, `miniapp.py`, `forge_runner.py` | 공식 키트 v5.3과 바이트 단위로 같아서 넣지 않았다. 실행하려면 `scripts/round4/`의 다섯 파일을 `kit/kit/`에 복사한다 |
| `kit/kit/checkout_*.py`, `adapter_checkout.py` | 추가: 결제서 발급 단계(규칙 바인딩, 범위 판정, 발급 증거, 결제 대화 전달) |
| `kit/kit/opening_compact.py` | 추가: 개장 때 모델 문맥을 줄이는 요약 |
| `kit/run_kit.py` | 추가: 컨테이너 진입점. 키트 `run`을 `kit_entry.py`를 거쳐 실행 |
| `kit/kit_entry.py` | 추가: 키트 함수 10곳 교체(아래 표) |
| `kit/llm_relay.py`, `llm_transport.py`, `llm_failover.py` | 추가: 모델 호출 중계와 실패 시 다른 모델로 넘기기 |
| `kit/deep_review.py`, `structure_state.py`, `opening_prompt.py`, `preforge_r4.py`, `send_owner.py`, `r4_customer_runtime.py` | 추가: 진단·구조 상태·개장 지시·forge 사전 등록·주인 알림·손님 응대 실행 보조 |
| `kit/Dockerfile`, `budget-policy.json`, `opening-order.json` | 실행 이미지와 설정 |

## 바꿔 끼운 곳 (kit_entry.py)

| 바꾼 대상 | 이유 |
|---|---|
| `TaskUpdater.add_artifact` (a2a) | 결제서 아티팩트를 한 장으로 고정하고 발행 기록을 남김 |
| `TaskUpdater.update_status` (a2a) | 결제서 없이 끝나면 `checkout_unavailable`을 명시 |
| `agent_kit.agent_app` | 처리 중 A2A 요청 수를 세어 서버 교체 때 대화를 끊지 않음 |
| `agent_kit.Mind.run_once` | 활동 수 집계, 교체 중 새 일 받지 않기, 주인 대상 이벤트 거르기 |
| `agent_kit.Toolbox.read` | 같은 도구 코드를 한 시간 안에 반복해 읽지 않게 막기 |
| `InMemoryTaskStore.save` (a2a) | 대기 중인 손님 작업에 새로 확인된 결제서를 이어 전달 |
| `agent_kit.Toolbox.call` (1차) | 예약 매입이 준비되면 그 손님 작업으로 결제서 배달 |
| `agent_kit.Toolbox.call` (2차) | 결제서 도구 호출에 규칙 바인딩·시장 확인 가드·손님 카드 실험 기록을 끼움 |
| `agent_kit.Mind.reply` | 답장이 규칙이 낸 결제서와 어긋나지 않게 검사 |
| `agent_kit.Mind.context` | 모델 문맥 조각을 고정 순서로 배열 |

핵심 원칙은 하나다. **LLM은 결제서를 더할 수만 있고, 값은 규칙이 정하며, 규칙이 낸 결과는 바꾸지 못한다.** 2차 `Toolbox.call`과 `Mind.reply` 교체가 이 원칙을 지킨다.

## 뺀 것

- 지갑 키, `.kit/`, `meshkit.json`, API 키가 든 파일(`agent.env`)
- 서버 운영용 사설 스크립트(크론 감시, 관측 대시보드)는 에이전트 키트가 아니라 빼고, 보고서에서 설명만 했다.
