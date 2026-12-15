# supply_batch v5 — 비활성 소스 준비본

`source/`의 `logic.py`, `permission.yml`, `test.py`만 소스 패키지다.
운영에 반영하거나 승인한 패키지가 아니다. 이 디렉터리는 런타임 도구
검색 경로 밖에 있다.

| SHA-256 | v4 기준 | v5 준비본 |
|---|---|---|
| 번들 | `374553ee5d3ab314344f70eab4be3ac2c158d8b2c7800715305f059706a8259c` | `f550577cb34526a72d5051870db8e7170d99ab05709149e95632a9c61e137614` |
| `logic.py` | `59035dc44d5649a3509f30aafec571ec7544a5b7433ed943fe4f5b9b6397bed2` | `c546575ec60c580f7804c10a112bbfe3475286f42498c146a3e4cdcf35f8102a` |
| `permission.yml` | `5573ad187d374c4bcccfaaa2c06258d53024b02e0dd520b546ea0799801ad03f` | `3e10e72f7b46b8e433412ca65834eb955adaeab69d1c315766e43407b4b7ff3a` |
| `test.py` | `c47e361982795bef11175df1e4247376e0fde0776be8d58373c7972d90aaff5f` | `e1d6f00fd6b778d36cc9270c421cc6d3360000d5be6d1cf18b8df60c813094f8` |

번들 SHA는 `approved_forge`와 같은 계산으로, `name`, `version`과 세 파일
바이트의 `sha256` 맵을 canonical JSON으로 직렬화한 후 해시한다. 줄바꿈과
인코딩을 바꾸지 않는다. `logic.py`는 `ccfea09`의 빌더
`candidate_bytes()` 결과 그대로다. `permission.yml`은 버전 5 및
`replaces: supply_batch@4`만 바뀌었다(권한, 결제 한도 5,000,000, 제한시간 150초 동일).

## 오프라인 재현

Windows에서 `round-4`를 작업 디렉터리로 실행한다. 설치, 키, 운영 데이터가
필요 없다. 검증기는 현재 로컬 작업 트리의 `management/approved_forge*.py`,
`kit/forge_runner.py`, `kit/tool_versions.py`를 사용한다. `kit` 두 모듈은
현재 로컬에 있지만 이 커밋에 포함되지 않으므로, 다른 체크아웃에서는 같은
파일이 있어야 재현할 수 있다.

```powershell
python -B -X utf8 staging/supply_batch_v5_preparation/verify_offline.py
python -B -m unittest discover -s management -p test_supply_batch_cost_candidate.py -v
```

- 로컬 `Broker._validate_publishable`의 바이트·권한 검사 및 변조 거부는
  통과했다. 로컬 v7은 두 실제 진입점(`forge_runner` 가드의 `test` 모드와
  `approved_forge_fixture_runner`)에서 v8 SHA 불일치로 거부되었다. v8
  원본 없이 실행하면 이 검증 뒤 `BLOCKED`와 종료 코드 2를 반환한다.
  지갑 서명자·토큰 없이 소켓을 차단하고 임시 루트만 사용했다.
- `test(run, kit)`는 호출자의 `kit`을 사용하지 않는다. 기존 포장 15개·견적
  5개·결제 흐름의 모의 확정 2건을 검사한다. 기존 포장 함수와 cap을 분리한
  v5 `_inspect_quote_units`의 SHA를 고정하고, 나머지 9개 공유 가드를
  sandbox가 복사한 **v8** stock 소스와 대조한다.
- cap 회귀는 초과 및 결제 잠금 후 상한 하락에서 모의 결제/확정 **0/0**,
  정확한 상한과 정상 단가에서 각각 **1/1**을 요구한다. 결제 잠금 전후
  재조회 위치와 `start`/`pay`/`confirmed` 저널 순서도 검사한다.
  이전 준비본 `5385c25b…`에서는 v7로 이 흐름을 확인했고, 별도 `77eaeaa`
  관리 회귀는 8/8 통과했다. 둘 다 현재 v8 핀 번들의 정상 시험을 증명하지 않는다.

## 독립 검증 결과와 남은 조건 (2026-12-08 19:15 KST)

- **stock v8:** 제공된 운영 확인값은 번들
  `364c5e329a96e10bc6cb25e9a79c44e69b70cac7eb8cc1826663bf3af8b38198`,
  `logic.py` SHA `0c5b5671d3b5862cae938be1d1036859118c4e97484b946aac272410545494f3`다.
  운영 워커의 `sandbox_dependencies`는 해당 v8 번들을 기준으로 하고, 소스
  패키지의 `test.py`는 워커가 복사한 로직의 정확한 바이트만 허용한다.
  독립 확인 시 Aquarium에서 이 버전의 게시된 파일만 읽어 로컬 임시 폴더에
  구성하고 `--stock-v8-tools`로 실행했다. 테스트 중 소켓 접근을 차단했다.
  실제 v8 바이트에서 두 Forge 진입점·가드 비교를 통과했다. 새 v5 번들
  `f550577cb34526a72d5051870db8e7170d99ab05709149e95632a9c61e137614`에서
  최초 상한 초과 및 직전 상한 하락은 각각 모의 송금/확정 0/0, 정확한
  경계 및 정상 단가는 각각 1/1이었다. 포장 15개·견적 5개를 통과했고
  fixture 결과는 `passed=true`, `paid=0`이었다. v7은 두 진입점에서
  거부됐다. 검증에 사용한 v8 복사본은 커밋하지 않았으며, 재실행하려면
  같은 해시의 허용된 오프라인 사본이 필요하다.
- **v4 베이스:** 로컬 포인터 및 세 원본 파일에서 정확한 번들 SHA를 재현했다.
  해당 디렉터리의 `forge.json`이 체크아웃에 없다는 진단은 그대로다.
  별도 임시 폴더에서 운영의 포인터·`forge.json`과 로컬의 바이트 일치
  원본 세 파일을 대조하여 `tool_versions.read_version` v4 확인을 통과했다.
- **새 replay 필수:** v4 승인 당시 sales replay는 v87이었다. 제공된 현행
  v90 번들 `bb8fc2495472a0f6fdf5622fc3dbe0e7f518f83e0bc75bc33df0f2fa044ab826`에서
  새 v5 번들을 대상으로 실제 발화 300턴 이상·오발급 0건을 새로 확인해야
  한다. v4 승인 증거는 재사용하지 않는다. 이 작업에서 새 replay 또는
  AppContainer·ACL·유휴 조건을 검증하지 않았고, 승인·큐·발행·롤백을
  실행하거나 승인/검토 문서·재생 기록을 생성하지 않았다.
