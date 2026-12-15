# 고정 readonly inventory bridge — 소스 준비 / 실재고 미조회

## 결과와 제한
- Claude 실제 CLI exact `claude-opus-5-5`로 decision_transport_launch.py에 `DecisionService.inventory()` 및 고정 `GET /api/owned-decision/inventory` 구현. 기존 loopback/host/proxy/origin/owner-header + miniapp_access cookie 보호를 그대로 거침. GET에 query/body(빈 JSON 포함)가 있으면 거절; POST/다른 경로/remote/무인증 거절. caller URL/경로/role 선택 인터페이스 없음.
- SDK 정확 계약은 `C:/Users/qkrgk/Projects/agent-course-round4/scripts/round4/market_kit.py:592-598,622-624`: `Market(base)` 후 `Market.call(method, path, role='buyer', **kw)`. **Market.request는 없음**; call 내부가 HTTP client.request를 호출. 기존 ctx['tokens'] dict를 SDK m.token에 참조 위임하여 `m.call('GET','/api/inventory','shop')` 한 번만 호출하고 client.close. HTTPTransport 자체 SDK 기본 retries=3은 유지하므로 전송 장애 시 물리적 연결 재시도 가능; 서비스의 call 호출은 1회.
- agent_kit.py:805-809에서 ctx를 Model/Toolbox/Mind에 공유, :838에서 기존 shop token 할당. 이미 주입된 toolbox.ctx 이용. 새 ctx/join/session 발급, token 추출/출력, quote/sign/payment/JWT 수행 없음. 부모 직접 readback 전 **현재 실제 재고 UNKNOWN**. FakeHTTP 결과는 실재고 성공 증거 아님.
- 출력은 unit/sku/grade/category/expiry/supplied_at/qty/price 및 제한된 cert body/signature 정보만 허용. 비허용 nested token/jwt/key 필드 제거, JWT/Bearer/PEM 형태 문자열 차단. 인증 credential을 응답으로 반환하는 기능 없음. client는 unit/SKU/grade/expiry/certpresent 요약만 출력; 원 JSON 파일 저장 안 함. cert는 allowlist projection이므로 임의 미지의 signed 필드까지 보존하는 범용 certificate transport가 아님.
- Hermes 독립 테스트가 cert.sig의 JWT 문자열 누출 및 signed `kind` 누락을 RED로 발견. 이후 **Hermes가 2행 안전 수정**: cert kind 허용, sig에도 기존 scalar secret filter 적용. 전체를 Claude 단독 저작으로 주장하지 않음.

## 실행 증거
- Claude argv: `claude -p <brief> --model claude-opus-5-5 --max-turns 16 --max-budget-usd 2.5 --output-format stream-json --verbose --permission-mode bypassPermissions --allowedTools Read,Edit,Write,Bash`.
- exit1 / subtype error_max_turns / CLI num_turns17(요청 cap16) / 비용 **$0.8087968** / modelUsage claude-opus-5-5 단독. 추가 Claude 호출 없음. 소스 최초 저장은 tool call9; 요청한 8턴 내 저장 목표 미달. 경계 테스트 최초 19행 RED 후 구현. 보고서 미저장 상태에서 cap 종료하여 Hermes가 이 보고서/독립 검증 완료.
- 원 stream/stderr/brief: `C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/inventory_bridge_claude.stream.jsonl`, `.stderr.txt`, `inventory_bridge_brief.txt`.
- RED.txt: 최초 endpoint 미구현 400 != 200. GREEN.txt: 저자 5개 성공.
- PARENT_RED_privacy.txt: secret signature 전파 반례 실패. PARENT_GREEN.txt: **7개, exit0**. Genuine official SDK Market + httpx.MockTransport: 정확 GET /api/inventory 1회, role 인증 내부 hash 비교, join/Signer.do/jwt_sign spy 각각 0. 실제 자격증명 사용 없음.
- PARENT_AFFECTED_GREEN.txt: test_decision_transport + test_owner_hold_transport **51개, exit0**. 최종 production/helper py_compile exit0.
- 확대 PARENT_REGRESSION.txt: 59개 중 1개 실패(exit1). 미변경 test_batch_cli.TestCmdExecuteFailClosed는 기존 `cmd_execute()`의 `nonce_required`를 구식 `fail_closed_no_parent_approval`로 기대함. batch_cli.py 변경 안 함. 실패 숨기거나 기존 테스트 수정 안 함. 읽기전용 check/facts/status 테스트 포함.
- 최초 독립 검증에서 잘못된 venv 경로로 exit127 발생(PARENT_RED.txt). round-4/.venv로 수정하고 진짜 RED/최종 GREEN 수행.
- PID52492 birth1795801851.837649 생존을 독립 psutil 확인. child는 actor stop/start/control/approval/cron/금융 변경하지 않음.

## 변경 파일 / 바이트 증명
- 기존 소스 변경은 D/decision_transport_launch.py만. 새 파일은 D/READONLY_INVENTORY_BRIDGE/* (client, 4 test modules, 로그, 이 보고서).
- hold_maintenance.py 최종 SHA256 **0f6b12ee72efeb8d54c20748e4fae3449c6eb760022dd5a918384420fd3f7cd1** 그대로.
- dt preimage SHA256 0f2e197912f08cd9d4288d6c77a2abdb4dcda65d6b2868738851c374ecba33c4. 추가 method/filter/import/route block만 역제거한 재구성 바이트가 prehash와 일치 확인(원래 return st 뒤 newline3). 다른 기존 로직 수정 없음.
- dt 최종 SHA256 5ad778d0de698fc2e2274a75004e7093edc2332f6239e3acfc8477fadca6251e.
- 최종 dt.source_manifest_sha(): 912ebad174e70ffe9f196f97436dee8c6e77b809d3845de2867f2681d677aeae.
- SDK market_kit.py SHA256 948e9a1a65a7f1b7baa022765945059e1816c07b060c3e690b4ba6b1efb9d2e4. 기존 source_hashes()는 sdk/agent_kit.py,miniapp.py,maroo.py만 포함하므로 **새 의존 market_kit.py는 현재 manifest에 자동 포함되지 않음**. 부모는 이 추가 SDK 바이트를 별도로 pin/검증해야 함. source_hashes 구조를 임의 확대하지 않음.

## 부모 전용 sourceapproval argv (child 미실행)
현재 살아있는 PARENT_HOLD_LAUNCH.py argv가 쓰는 실제 승인 파일:
- maintenance: C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/round4_hold_1575912758547845241/maintenance_certphase_approved.json
- route: 같은 디렉토리/route_certphase_approved.json
- scope: D의 형제 SCOPE_EXPANSION_1575830041672032368/selftest_fix/correction_v1/PARENT_ACCEPTED.json (기존 그대로; 변경 대상 아님)
부모 검토/백업 후에만 다음을 D cwd에서 실행. 기존 helper로 재계산하며 판매/execute 승인 만들지 않음. D/HOLD_MAINTENANCE_HARDENED.json은 현재 live argv 대상이 아니므로 그것만 바꾸어서는 안 됨.

```bash
'C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/.venv/Scripts/python.exe' -c 'import json,sys; from pathlib import Path; import hold_maintenance as hm, decision_transport_launch as dt; a=hm.make_approval(dt.ROOT); a["parent_accepted"]=True; r=dt.route_template(); r.update(decision_route_accepted=True, activate_actor=True, source_manifest_sha256=dt.source_manifest_sha()); assert all(r[k] is False for k in ("forge_authority","quote_accepted","pay_accepted")); Path(sys.argv[1]).write_text(json.dumps(a,indent=2)+"\n",encoding="utf-8"); Path(sys.argv[2]).write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8"); dt.write_manifest(); assert hm.approval_problems(dt.ROOT,Path(sys.argv[1]),a)==[]; assert dt.route_problems(sys.argv[2])==[]' 'C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/round4_hold_1575912758547845241/maintenance_certphase_approved.json' 'C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/round4_hold_1575912758547845241/route_certphase_approved.json'
```
재계산 대상은 maintenance의 source_manifest['decision_transport_launch.py']와 decision_source_manifest_sha256, route의 source_manifest_sha256, D/DECISION_TRANSPORT_MANIFEST.json의 sources/digest. DECISION_EXECUTE_APPROVAL.json은 승인을 갱신하지 말고 stale fail-closed 유지. 신규 client/test는 현재 production manifest 상수에 속하지 않음; 부모 별도 review artifact로 취급. 원 HOLD acquisition_mode와 기존 모든 금지 권한 유지.

승인 재계산만으로 cached actor가 갱신되지는 않음. **부모가 검토한 기존 RootHOLD bootstrap으로 최소 재기동**한 뒤 다음 고정 client 실행; child는 실행하지 않음:

```bash
'C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/.venv/Scripts/python.exe' READONLY_INVENTORY_BRIDGE/inventory_client.py
```
이 helper는 batch_cli._rpc('GET','inventory')를 사용, read_app_key cookie/X-Owner-Decision 헤더 구현 재사용. caller URL/args 없음. 실제 auth GET 결과를 부모가 확인해야 최종 live 수용 가능.
