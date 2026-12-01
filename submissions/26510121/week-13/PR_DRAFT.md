# Week 13 PR 준비

PR 제목은 `[week-13] 26510121`입니다. 대상은 `Q00/ai-agent-engineering-101:main`, 제출 브랜치는 `seochanit:week-13`입니다. 과제 파일은 `submissions/26510121/week-13/`에 모읍니다.

공개된 [Week 13 과제 안내](https://github.com/Q00/ai-agent-engineering-101/blob/main/week-13.html#L705-L713)의 마감은 다음 주 수업 시작 전입니다. [강의 자료의 모의 결제 레이어](https://github.com/Q00/ai-agent-engineering-101/blob/main/week-13.html#L589-L663)로 필수 과제를 재현할 수 있습니다.

## 기존 가게에서 활용할 수 있는 부분

| 기존 코드 | Week 13에 가져갈 부분 |
| --- | --- |
| [`round-4/test_kit.py`](../round-4/test_kit.py#L137)의 `test_household_text_only_a2a_delivers_a_verifiable_checkout_to_the_buyer` | 가격 제안, 구매자 수락, 같은 거래의 검증 가능한 체크아웃을 만드는 오프라인 재현 경로 |
| [`round-4/shop/settlement.py`](../round-4/shop/settlement.py) | 기존 체크아웃과 시장 정산의 연결을 확인하는 코드. Week 13 로그에서는 사용할 계약 ID와 해시를 별도로 확인 |
| [`round-4/test_aftercare.py`](../round-4/test_aftercare.py#L57)의 `test_promised_refund_uses_original_payer_and_can_only_be_claimed_once` | 원 결제자 환불과 중복 청구 방지 동작을 확인하는 참고 사례 |

확인한 기존 코드와 로그에서 Week 13 계약·거래 이벤트 스키마, 세 계정 장부, 같은 거래의 환불 검산까지 이어지는 실행 결과는 찾지 못했습니다. 오프라인 미니앱 경로를 사용하면 PR에 해당 실행 환경을 표시하고, 실거래를 입력으로 모의 정산했다면 원 거래와 모의 환불의 범위를 각각 명시합니다.

위 체크아웃과 환불 테스트는 모두 로컬에서 통과했습니다. 체크아웃 테스트는 가짜 에이전트로 실행되며 `AgentCard.skills` 누락 경고가 출력됐습니다. 두 테스트의 결과는 아래 체크리스트에 필요한 Week 13 실행 로그를 대신할 수 없습니다.

## 제출 직전 확인

- [ ] 팀 미니앱에서 하나의 거래를 실행하고 로그에 협상 합의문, `meshkit.transaction-contract/v1`의 `body`·`hash`·`auth_tags`, 결제 라우팅 판정, 세 계정의 정산 항목과 잔고 합 `0`, `meshkit.transaction-event/v1` 정산 이벤트를 순서대로 남겼습니다. 이벤트에는 원 계약 ID·해시와 `platform_auth_tag`가 있습니다.
- [ ] 같은 거래의 원 장부 항목을 보존한 채 각 계정에 반대 항목을 추가했습니다. `refunded` 상태, 환불 후 잔고 합 `0`, 유저·판매자의 거래 전 잔고와 환불 후 잔고가 각각 일치한다는 검산을 로그로 남겼습니다.
- [ ] 재현에 쓰인 실행 코드, `auto_limit`·`trusted`·`blocked`가 있는 `mandate`, 계약 스키마, 실행·검증 명령을 포함했습니다. 다른 작업 트리의 미커밋 코드 없이 검증 명령을 재실행했습니다.
- [ ] Recorder에 사용한 LLM 지시, 실행 시도와 판정, 폐기한 시도와 이유, 실제 인간 개입을 기록했습니다. 공개 diff에서 API 키, 지갑 개인키, 미니앱 접속 코드가 제외됐는지 확인했습니다.

## 복사용 PR 본문

아래 대괄호를 실제 실행 결과로 교체한 뒤 사용합니다.

```markdown
## 제출물

- 거래 기록 1건 — `[로그 경로와 해당 줄]`. `[미니앱과 실행 환경]`에서 협상·계약·결제 판정·정산·기록을 재현했습니다. 계약 ID는 `[ID]`, 결제 라우팅은 `[판정]`, 정산 후 세 계정의 잔고 합은 `[검산 결과]`입니다.
- 같은 거래의 환불 1건 — `[로그 경로와 해당 줄]`. 원 결제 항목을 보존하고 반대 장부 항목을 추가했습니다. 상태는 `[상태]`, 환불 후 잔고 합은 `[검산 결과]`입니다. 유저 `[거래 전 → 환불 후]`, 판매자 `[거래 전 → 환불 후]`입니다.

## 재현 및 검증

- 실행 명령 — `[명령]`
- 재생 또는 검증 명령과 결과 — `[명령과 실제 출력]`
- 실행 코드·mandate·계약 스키마 — `[경로]`
- Recorder — `[경로]`
- 모의 결제 범위 및 실행 한계 — `[확인한 범위]`
```

Round 4 작업이 있는 현재 작업 트리와 섞이지 않도록 제출 브랜치는 별도 작업 트리에서 준비합니다. 코드를 푸시한 뒤 GitHub의 [Week 13 PR 비교 화면](https://github.com/Q00/ai-agent-engineering-101/compare/main...seochanit:week-13?expand=1)에서 위 제목과 실제 결과를 채운 본문을 사용합니다.
