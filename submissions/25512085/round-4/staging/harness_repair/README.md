# 운영 v90 하네스 수정 후보 (비활성)

작업 트리의 `kit/agent_kit.py`나 판매 도구를 복사하지 않는다. `build_candidate.py`는 Git `df87e545`에서 운영 키트 바이트를 읽고 SHA-256 `e1d1fa8935b983da1b9a83ecac54bb1154b6278e1a6e3127f415d61b2c4a38db`를 확인한 뒤 새 디렉터리에 변경 파일만 생성한다. 이 디렉터리는 전체 런타임이 아니며, 빌드는 설치·서비스 재시작을 수행하지 않는다.

저장소 루트에서 다음 명령을 실행한다. 프로젝트의 Python 환경과 기존 키트 모듈이 필요하다. 기존 디렉터리를 출력 대상으로 지정하면 빌드가 실패한다.

```powershell
$stage = 'submissions/25512085/round-4/staging/harness_repair'
$py = '.\.venv\Scripts\python.exe'
$out = Join-Path "$env:LOCALAPPDATA\Temp\opencode" ("harness-repair-" + [guid]::NewGuid())
& $py -B "$stage/build_candidate.py" $out
& $py -B "$stage/test_react.py" --candidate "$out/agent_kit.py" -v
& $py -B "$stage/test_model_fix.py" --candidate "$out/agent_kit.py" -v
& $py -B "$stage/test_policy_fix.py" --candidate "$out/agent_kit.py" -v
```

- 고객 도구 추천은 이름·설명·통계를 같은 잠금 구간에서 읽는다. 가게의 고객 응대 중에는 허용된 등록 도구만 추천하며, 라우터가 실패해도 그 목록을 넘지 않는다. `reply`는 고정 동작이다. 정산 조회 권한을 추가하지 않았고, 모델이 재고를 반드시 조회하도록 강제하지도 않는다.
- `sleep`은 유효한 숫자를 정수 초로 변환한 뒤 30~3600초로 제한한다. 잘못된 값과 비유한 값에는 300초를 사용한다. 대화 이력은 태스크당 최근 20쌍(항목 40개)을 보존한다. 이는 SDK가 별도로 관리하는 태스크 저장소의 수명 정책이 아니다.
- `cmd_run`은 디렉터리 조회 실패, 정상 정리 또는 인터럽트 시 백그라운드 작업에 종료 신호를 보낸다. 이미 시작한 홍보 호출을 취소하지는 않는다. 대기 중인 워커는 다음 15초 주기를 기다리지 않고 깨어난다.
- 모델 HTTP 요청은 전용 자식 프로세스가 수행한다. 전체 기한이 지나면 자식을 종료하고 파이프와 스레드를 회수한다. 요청 데이터와 인증 헤더는 명령줄이 아닌 비공개 파이프로 전달한다. 모델 요청당 프로세스 생성 비용이 생기며, 180초 기본값과 A2A 응답 예산 70초는 그대로다.
- `sync_policy_trust.json`은 서명된 파일이 아니다. 프로젝트 바깥 키트 디렉터리에서 운영자만 이 파일을 교체할 수 있어야 한다. 버전 교체 시 검토한 번들 SHA-256을 등록한다. 매니페스트가 없거나 손상되면 예전 번들로 대체하지 않고 호출을 거부한다. 다른 도구와 결제 권한은 변경하지 않는다.
- 시험은 합성 모델·지갑 대역과 격리된 파일을 사용한다. ASGI 시험은 실제 `SendMessage` 요청을 처리하지만 네트워크에서 가게를 띄우지 않는다. 실제 GPT, 거래 원장, 운영 고객 채널, 753건 재생을 사용하지 않는다.
