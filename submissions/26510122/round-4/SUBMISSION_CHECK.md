# Round 4 제출 점검

2026-12-15 KST. 보고서의 실제 수치와 재현 범위는 REPORT.md 참조.

- [x] 제출 경로 submissions/26510122/round-4 및 같은 학생 r4-operator.
- [x] 운영 원본 DB·지갑·매입·서비스 보존. 별도 round-4-submit-26510122 체크아웃에서 제출 준비.
- [x] agent.json, tools/, notes.md, card.json, app/ 및 logs/forge.jsonl·react.jsonl·agent-kit.log 포함.
- [x] 운영 원본 로그와 tool/code 스냅샷 241파일의 바이트 해시 일치. 실제 원본을 편집하지 않음.
- [x] 과거 evidence/ 1,854파일은 기존 공개 커밋·Git 이력·경로별 blob 인덱스로 보존. 새 아카이브 없이 필수 파일이 GitHub 변경 화면에 보이도록 패키징. 운영 파일 삭제 없음.
- [x] 기본 toolbox 17개의 forge.json 파일 해시 일치. 활성 보조 native 도구의 당시 사본도 별도 보존.
- [x] 제출용 체크아웃 회귀 197개 실행: HOST front 145통과·1제외, task state 51통과. 활성 Python 소스 140개 구문 검사 통과.
- [x] 실제 정산 5건은 장부에서 분리 추출했고 대금·수수료 tx 10개의 온체인 성공 receipt 확인.
- [x] 12/14 23:59:59 KST 블록 25,826,858의 잔액 1,391,426.898크레딧 조회. 공식 마감 보드 스냅샷이라고 주장하지 않음.
- [x] 기존 이력 blob 3,309개(26,273,517바이트)와 새 운영 스냅샷에서 알려진 실제 키·토큰·고객 권리·JWT 및 키 패턴 점검. 마스킹 테스트의 PEM 헤더 3건은 본문 없는 fixture로 분류. 최초 결과 보존.
- [x] DB, wallet keys, .kit/, .env, meshkit.json, 개인 API 인증은 제출 대상에서 제외.
- [ ] 원본 logs/agent-kit.log 안의 실제 정산 완료 줄: 존재하지 않음. 별도 정산 자료와 RPC 증거로 보완하고 이 한계를 명시.
- [ ] 데모데이 YouTube 링크: 사용자가 제공하면 PR에 추가.

현재 upstream에는 check_round4.py 또는 check_week12.py가 없다. 존재하지 않는 검사를 통과했다고 쓰지 않는다. 실행한 회귀·소유권 검사와 PR 원격 검증은 logs/submission-20261215/의 추가 JSON/로그로 확인한다. 커밋을 squash하거나 과거 실패를 지우지 않는다.
