# 부모 독립 검증 / 저자 보고서 수용 제한

- 실제 Claude CLI 종료0, success, num_turns15, 비용 $1.0069586, modelUsage는 claude-opus-5-5 단독. 요청 cap16/$2.5 유지, 추가 Claude 실행 없음. 처음 inventory artifact는 저자 turn7 저장 보고. PARENT_EXECUTION.json에서 원 production/source 437파일 hash 변화 없음.
- **저자 process 결론 오류**: agent_kit.py 이름만 찾은 0개는 actor 부재 증거가 아니다. 독립 psutil 스캔에서 기존 PARENT_HOLD_LAUNCH.py PID52492/birth1795801851.837649 및 venv wrapper PID62512/birth1795801851.8201797 확인. 이 launcher 7,13-16행은 bootstrap_hold 후 transport.run; decision_transport_launch.py 3-6행은 기존 actor 내부 ctx/token 유지 설명. 따라서 '프로세스 없음/토큰 없음/공식 kit 다시 시작' 권고를 **채택 금지**. 생존 actor의 메모리에 token이 있을 가능성과 지원되는 readonly GET 노출 여부는 별도 조사 필요. 토큰 추출/재시작/새join 하지 않음.
- 실제 GET는 **무인증 401**뿐이며 인증 inventory 조회는 미달. inventory SKU/unit/grade/expiry/cert/cost는 UNKNOWN. 401은 재고0도 아니고 기존 role 실패도 아님. 원 localhost404와 구별은 타당.
- SDK miniapp.py 345-351행에는 GET /api/state만 존재하고 /api/inventory proxy 없음. maroo.py는 chain adapter(1행)이지 inventory getter 아님. market_kit.py Market.request 및 agent_kit ctx token 계약은 저자 artifact에 기술. decision transport의 기존 GET /api/owned-decision/status(988행)는 inventory getter가 아님. 새로운 endpoint/GET shim은 만들지 않음.
- **3성공 source trace 미완료**: 저자는 마지막 답에서 당시 issuer path:line 조사하지 못했고 공식 Toolbox 성공 경로는 추정임을 명시했다. seq16584는 public settle만 확인, VERIFIED_SOLD_UNITS 미포함. ARCHITECTURE_DIAGNOSIS.ko.md의 PAST 공식 경로 단정 및 3회실패 최종원인 단정은 수용하지 않는다. source/current-price TTL blocker와 과거 2건 검증기록만 제한적으로 사용.
- SAFE_RESTORE_HASH_PROOF의 승인preimage 발견은 유효하나 JSON 내 명령의 escaped quote를 그대로 복사하지 말 것. 아래 부모 전용 명령으로 대체. **이번 조사에서는 복원 실행 안 함.** Git dirty/staged 보존. 새 gate/판매phase/production파일 수정 없음.

## 부모 승인 후에만 실행할 exact restore command (Git Bash; 미실행)

```bash
cd 'C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565' && (
  set -eu
  expected='0f6b12ee72efeb8d54c20748e4fae3449c6eb760022dd5a918384420fd3f7cd1'
  rejected='d0ebd2f1f3dc0af5050c54fcee7f5ad89ccc71c53afff1d1c75cc5af5117706f'
  src='SALE_EXACT/hold_maintenance.before.py'
  saved='READONLY_ARCH_DIAG/hold_maintenance.rejected_candidate.raw'
  tmp='hold_maintenance.py.parent_restore.tmp'
  test "$(sha256sum hold_maintenance.py | cut -c1-64)" = "$rejected"
  test "$(sha256sum "$src" | cut -c1-64)" = "$expected"
  test ! -e "$saved"
  test ! -e "$tmp"
  cp -p hold_maintenance.py "$saved"
  test "$(sha256sum "$saved" | cut -c1-64)" = "$rejected"
  cp -p "$src" "$tmp"
  test "$(sha256sum "$tmp" | cut -c1-64)" = "$expected"
  test "$(sha256sum hold_maintenance.py | cut -c1-64)" = "$rejected"
  mv -f "$tmp" hold_maintenance.py
  test "$(sha256sum hold_maintenance.py | cut -c1-64)" = "$expected"
  sha256sum hold_maintenance.py "$saved"
)
```

이는 바이트 복원만이다. live module reload/restart/maintenance해제/핀재작성 명령이 아니다. 이미 살아있는 actor를 다시 시작해서 인증을 얻으라는 저자 권고는 금지 상태 유지.
