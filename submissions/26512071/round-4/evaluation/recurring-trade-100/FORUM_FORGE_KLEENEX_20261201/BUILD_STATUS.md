# 크리넥스 포럼 도구 forge 구축 현황 (2026-12-01, Claude Code)

사용자 승인: "forge 1회 승인", "네, 구축 시작". 기존 forge gate 두 개(FORGE_ONCE, SCOPE_EXPANSION)의 state와 counter는 손대지 않는다.

## 1. 완료: 1회 forge gate (`forum_forge_gate.py`) — 7/7 OK (`raw_logs/gate_tests_20261201_run2.txt`)
- 허용 이름은 `forum_kleenex_announce` 하나다. permission은 정확히 다음과 같아야 한다: market.ourolabs.ai, 상태 파일 3개 쓰기, shop identity, wallet 없음, pay_limit 0, timeout 120.
- slot은 `original` 하나다. O_EXCL admission을 먼저 쓰고, crash가 나도 slot은 소진된다. reset API는 없다. 거절마다 denied 이벤트를 남긴다.
- test mode는 admit된 forge 안에서만 허용한다. call/run은 Parent가 completion sha와 logic sha를 모두 pin한 PARENT_RUN_ACCEPTANCE가 있어야 한다.
- signer grant는 gated path에서 정확한 permission일 때만 나간다.

## 2. 발견한 핵심 제약
- HOLD(`hold_maintenance`)는 Toolbox 인스턴스마다 `run/call/forge`를 거부 메서드로 덮어쓴다. 그래서 class 수준 wrapper는 HOLD 아래에서 실행되지 않는다. `super().forge`를 쓰면 소진된 scope gate에 막힌다.
- 유일하게 올바른 연결점: HMC의 거부 메서드가 등록된 **forum phase**로 위임하는 것(sale phase와 같은 패턴, guard identity 보존). 그 phase가 `Gate.admit_forge(box, args, 원 SDK Toolbox.forge)`와 `Gate.run_refusal`을 거쳐 원 SDK run을 부른다.
- 도구 코드는 공식 MarketAI가 SDK의 `forge_tool` move(WORLD+FORMAT)로 생성해야 한다. 엔지니어링 코드는 forge 대상이 아니다.

## 3. 남은 단계 (순서대로)
1. **HMC forum phase**: candidate_hold_maintenance에 `register_forum_phase`를 추가한다. denied forge/run/call은 이름이 `forum_kleenex_announce`일 때만 phase로 보낸다. 실행은 sale phase가 열린 동안에만 허용한다. 기존 HOLD·sale 테스트 전체를 회귀시키고 실제 install 기준으로 검증한다.
2. **생성 경로**: native-offer처럼 loopback+app-key 고정 RPC를 둔다. body/query는 받지 않는다. 고정 brief를 넣어 공식 `Model.complete`를 1회 호출하고, `forge_tool` action만 gate로 넘긴다. decision_transport 변경이 필요하므로 새 route 승인을 받아야 한다.
3. **brief 고정**: 게시문은 활성 sale activation의 가격·unit·등급 C·보증 없음·URL만 사실대로 담는다. activation 하나당 1회만 게시하고 readback한다. 판매 창이 닫혀 있으면 게시하지 않는다.
4. **fixture 전체 양성**: 실제 install → fake Model의 forge_tool → sandbox test 통과 → Parent pin → sale phase 열림 → fake forum POST 1회 → 중복 0 / 창 닫힘 0.
5. **실운영**: HMC 재채택(D) + 새 maintenance 승인 → actor 교체 → 생성 1회(승인된 forge slot 소진) → 생성 코드 검토 후 pin → 다음 판매 창과 동시에 게시.

각 실운영 단계마다 actor 재시작이 필요하고, 그때 공개 상점이 잠시 내려간다.
