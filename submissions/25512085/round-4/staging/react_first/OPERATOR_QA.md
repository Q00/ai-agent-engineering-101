# Aquarium 운영 QA: sales_react_v1

운영자용 수동 실행 항목이다. 가게의 고객 메시지 처리 코드에는 들어가지 않는다.

```powershell
# Aquarium에서, 프로젝트나 토큰을 인자로 넘기지 않고 실행한다.
$homeDir = 'C:\ProgramData\AquariumMarketApproval'
$qa = "$homeDir\project\qa\sales_react_v1\run.py"
& "$homeDir\client-app\runtime\python.exe" -I -B $qa --check flow
& "$homeDir\client-app\runtime\python.exe" -I -B $qa --check corpus
```

- `flow`: 고정된 견적용 키트와 판매 도구 쌍을 격리 디렉터리에서 시험한다. ReAct 선호출 경로, 가격 문의·수락·변동, 최종 답변 및 결제서 첨부와 서명 개수, 턴별 70초를 검사한다. 모델·서명·재고만 모의한다. JSON의 `passed`와 **종료 코드 0**을 함께 확인한다.
- `corpus`: 기존 원본과 기대값의 무결성을 확인하고 기존 사례의 인계 범위를 집계한다. 이 집계는 753건의 실제 ReAct 답변을 실행했다는 뜻이 아니다.
- QA의 관리 단위는 `project\qa\sales_react_v1`이다. 버전이 다르면 기존 디렉터리에 덮어쓰지 않는다. 기존 `project\qa\sales_handler`와 그 manifest는 수정하지 않는다. 구 게이트, 자동 게시 작업, 운영 키트 및 판매 파일은 등록 대상이 아니다.
- 설치기는 보호된 QA 상위 디렉터리에서 ACL을 상속하고, 비활성 임시 디렉터리에서 먼저 검증한 뒤 이름을 한 번에 변경한다. 설치된 위치에서 즉시 재실행한다. 같은 경로의 파일이 다르면 실패한다.
