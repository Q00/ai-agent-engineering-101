# outseop-r4 — Round 4 최종 제출

2026-12-15에 운영 폴더에서 별도 체크아웃으로 고정한 제출물이다. 실제 결과·모델과 도구의 역할·시행착오·미해결 한계는 [REPORT.md](REPORT.md), 제출 점검은 [SUBMISSION_CHECK.md](SUBMISSION_CHECK.md)를 먼저 읽는다.

- 등록 이름은 outseop-r4다. 운영 모델은 agent.json의 market 수업 모델이고 구현·검증에는 Codex의 도움을 받았다.
- agent.json, tools/, notes.md, card.json, app/와 필수 로그 3종을 보존했다. notes.md와 카드에는 과거 상태가 남아 있으므로 최신 운영 현황으로 오해하지 않는다.
- 운영 코드와 변경 이력은 [r4-operator](../r4-operator/README.md)에 있다. 기존 도구의 frozen Python 의존성과 현재 보조 native 도구 사본도 포함했다.
- 운영 DB·.kit/·지갑 키·meshkit.json·API 키는 제출하지 않는다. 개인 설정 없이 이 폴더에서 서비스를 시작하면 기존 가게를 이어받을 수 없다.
- 실제 정산은 5건이다. 원본 agent-kit.log에는 정산 완료 줄이 없어 별도 장부 파생 자료와 온체인 receipt 증거를 붙였다. 모의 정산을 실제 매출로 세지 않는다.
- 시장 운영 종료 이후 PR을 제출하며 YouTube 데모 링크는 아직 없다. 운영 원본은 중지하거나 초기화하지 않았다.
