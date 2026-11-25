# 결과 보고 (부모 독립 검증 대기)

**활성 상태:** actor pid 66752(birth 1795609933.9971)가 `DeskToolbox`, `a2a → customer_desk`, `GasGuardedSigner`로 실행 중이다. 터널은 51876(birth 1795607309.4915)을 그대로 유지했고 health는 true다. URL은 https://reconstruction-hundreds-nicholas-pickup.trycloudflare.com 이다.

**실제 AI 증명 (live, 주입 모델 아님):** 공개 URL로 구매가 아닌 문의 2건을 보냈다. 두 건 모두 `desk=ai`였고 모델 응답은 5.2 s와 4.7 s, 전체 응답은 7.8 s와 6.7 s였다.
- 김치 문의 응답: 한상궁김치 총각김치 2kg, 14,500 credits, C등급, 남은 기한 약 42.1시간. 거절하지 않았다.
- 상품 목록 응답: 홀더는 4,500 credits/A등급이며 다른 거래에 예약돼 구매할 수 없다고 안내했다. 김치는 14,500 credits/C등급으로 안내했다. 커튼 혼동은 없었다.
- JWT, 예약, 결제는 모두 없었다. `kimchi_checkout_state_v1.json`도 생성되지 않았다.

**처음 실패한 이유:** 직전 세대 47040은 자체 system prompt를 썼다. 모델 데스크는 kit의 system text로 시작하는 호출만 받기 때문에(`not_the_kit`) 2.5 s 만에 OSError가 나고 fallback으로 답했다. 증거는 `live-probe-47040-fallback.json`에 보존했다. 이후 system을 공식 `kit.WORLD+'\n\n'+kit.FORMAT`으로 바꿨다. 이 과정에서 줄바꿈 리터럴 컴파일 오류가 생겼고, 재시작 전에 `fix_literals.py`로 수정한 뒤 py_compile을 통과시켰다.

**fixture (주입 모델이며 live AI 증명이 아님):** 12개 스위트 91개 테스트가 모두 OK다(`regressions-final.txt`). 데스크 테스트 16개는 다음을 확인한다.
- RED 기준선
- '김치 살게요', 19:07 조건부 문의, 거절 표현, 커튼이 카탈로그 첫 항목인 경우의 결합
- 위조된 이력, 잘못된 가격, 예약된 유닛 차단
- 실제 forge 도구로 ephemeral EIP191 JWT 발급, 서명 전 RESERVED 저장, 멱등, 유닛 배타

**보존한 것:** q4 `checkout_state_v3.json`(e783887c…)과 `.kit/gas_budget_guard.sqlite3`(debd1996…)은 변경되지 않았다. `kimchi_one_unit` DB도 건드리지 않았다. 등록된 business 도구는 수정하지 않았다. 지출, 조달, 자기 구매는 없었다.

**미검증 항목과 한계:** `RESULT.json`의 `unverified_limits`를 참조한다. 실제 유닛 구매 경로는 live에서 검증하지 않았고, Mind의 모델 호출과 동시에 부하가 걸릴 때의 지연도 측정하지 않았다.
