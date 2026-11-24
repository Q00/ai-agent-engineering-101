# 온종일마트 Round 4 — 코드 작업

**실행:** 기존 에이전트 실행 인자와 브리지 설정은 그대로 두고, 진입점만
`scripts/round4/agent_kit.py` 대신 제출 폴더의 `bridge/run_agent.py`로 바꿉니다.
재시작할 때도 이 진입점이 필요합니다. 기존 Mini App `Gate`가 켜지는
`--app … --app-tunnel` 또는 `--app … --app-host …`에서만 코드 작업이 열립니다.
Gate 없는 로컬 Mini App과 공개 에이전트 카드/A2A에는 코드 작업 승인 경로가 없습니다.

1. 미니앱에서 **코드 작업**을 열고 도구 이름, 재현 조건, 기대 결과를 제출합니다.
   일반 채팅은 기존 경로를 쓰므로 코드 요청은 이 폼에서만 하세요. 비밀정보를 넣지 마세요.
2. 접수 번호를 즉시 받고 `queued → drafting → verifying → review_required`를 확인합니다.
   워커는 하나이며 검토 대기를 포함해 최대 5건을 받습니다. 실패·차단 시 자동 재시도나 반영은 없습니다.
   코드 워커는 `mind.run_once`/대화 기록과 독립적이지만 **같은 모델 브리지의 동시성 한도**를 공유합니다.
3. 검토에서 테스트 증거, 권한(호스트·쓰기·신원·서명/결제·자동 A2A), 전체 diff와 두 해시를
   확인한 뒤 승인 또는 거절합니다. 승인 시 `applying`에서 정확한 파일로 격리 테스트를
   다시 실행한 뒤 기존 `forge_tool`로 승격합니다. 결과는 `applied`, `failed`, `blocked`,
   `stale` 중 하나입니다. 페이지가 열려 있으면 검토 필요/완료 등 상태 변경이 표시됩니다.

증거: `.kit/codedesk/jobs/`에 요청, 대상 소스 스냅샷, 후보 및 검증 증거, append-only 상태
이벤트가 저장됩니다(Linux 0700/0600). 500건 보존 상한에 도달하면 새 요청을 거절합니다.
재시작 시 검토 대기는 유지되고, 중간 상태는 `failed`(interrupted)로 기록됩니다.
`applying` 중단이면 재시도 전에 실제 도구와 forge 로그를 확인하세요.
승인 후 후보 또는 기준이 바뀌면 새 요청과 검토가 필요합니다.

**검증 범위:** Linux `bubblewrap`, `prlimit`, 시스템 `/usr/bin/python3`, `libseccomp.so.2`가
필요합니다. 호환되지 않거나 격리 probe가 실패하면 반영하지 않습니다. 시스템 Python 런타임
경로만 읽기 전용으로 마운트하고 `/work`, `/tmp`는 임시 파일시스템입니다. 운영 홈·프로젝트·
지갑·환경변수·실네트워크는 테스트에 넘기지 않습니다. `httpx`는 import 가능한 오프라인
stub이며 HTTP 동작은 테스트에서 모킹해야 합니다. Mock Kit와 `/work/policy.json`도 테스트 전용입니다.
테스트는 실제 `run` 호출과 JSON 반환을 확인하되, 생성된 회귀테스트의 완전성이나 운영 런타임
안전을 보장하지 않습니다. 승격 후에는 기존 공유 실행기와 운영 권한을 사용합니다. 이 격리는
**코드 작업 폼을 통해 생성·검증한 후보에만** 적용되며 일반 에이전트의 기존 동작은 바꾸지 않습니다.

저장소 루트에서 외부 모델·거래 없이 검증:

```sh
python -B -m unittest discover -s submissions/25512085/round-4/bridge -p 'test_codedesk.py' -v
node submissions/25512085/round-4/bridge/test_codedesk_ui.cjs
```

Linux에서 위 Python 명령의 `SandboxSmoke`는 실제 bwrap에서 호스트 루프백 리스너 차단,
호스트 파일 및 읽기 전용 마운트 쓰기 차단, 회귀테스트 성공·실패와 자원 제한을 확인합니다.
Windows는 API·승격 검증을 mock으로만 실행하며 `SandboxSmoke`는 건너뜁니다.
