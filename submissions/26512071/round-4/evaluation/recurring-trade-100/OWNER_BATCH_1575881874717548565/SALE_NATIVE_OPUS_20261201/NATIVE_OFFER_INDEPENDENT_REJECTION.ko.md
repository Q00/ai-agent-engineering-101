# 독립 검증: REJECT / live 적용 금지

정확한 Claude `claude-opus-5-5` 1회 실행: init.model 및 모든 assistant model 일치, fallback 없음, exit 0 / success / 18 turns / $1.3927652 / 354.40초. CLI native exe SHA는 SERVICE_LAUNCH의 f6bc9de38f507c36c9a3bb0085a59a27e32156e2208252bf1707c4e3ef309114와 일치했다. 원시 실행 영수증: `C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/native-offer-author-1796088454029013300/{launch.json,stream.jsonl,exit.json}`. 추가 CLI/수정 저자 호출 없음.

## 통과한 범위
- fixed POST `/api/owned-decision/native-offer` 및 client, HMAC selection/HOLD/error capture, once-only intent 구현.
- 독립 재실행: 새 테스트 22 + 기존 transport/readonly 65 = 총 실행 87, exit0/OK. 원시 stdout: `C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/native-offer-independent/tests.txt`. 이것은 테스트 실행 수이며 독립 의미조건 87개라는 주장이 아니다. Starlette httpx deprecation warning 있음.
- 기존 실데이터 stage는 거절된다. 최초 14915/14916 실패 기록은 수정하지 않았다. 실제 새 MarketAI 호출 및 활성화 없음.

## 승인 불가: 필수 요구 미충족
1. `load_candidate`는 `own_aliases_derived=true`, `own_alias_source` 문자열, RESULT의 producer SHA와 ledger_complete를 신뢰한다. 실제 signed journal 전체 alias 도출/ledger eligibility 재계산/producer 원문 해시 및 raw native 출력 P 검증이 없다. Parent preparation CLI 미작성. 이 상태에서 true를 수동 기입해 통과시키면 안 된다.
2. root/wallet/URL/인증 원문 hash/current certificate/expiry/full input/source closure가 검증되지 않는다. 독립 반례: 동일 fixture RESULT/pointer를 둔 채 inventory에 foreign root/wallet/URL, A-grade foreign certificate, expires_at=1을 넣어도 `load_candidate`가 15000을 반환했다. 이 반례는 fixture consume stand-in으로 검사 경계 누락을 입증한 것이며 실제 reader 양성 증거가 아니다.
3. 양성 테스트는 원본 reader 소비를 `consume` stand-in으로 대체한다. 실제 frozen producer→원본 reader→route/client→봉인 양성 경로는 미검증이다. fixture15000은 실 native P 아님.
4. 비용 parts의 합만 확인하며 독립 fresh cost/source 재검증이 없다. own bounds를 실제 cost proof처럼 대체해서는 안 된다. TTL은 inventory fetched_at+cap 기반이며 raw native/model 원래 만료 최소값 검증과 모델 응답 후 만료 재검사가 빠져 있다.
5. 원문 snapshot 입력 보존 및 해시 바인딩이 부족하다. reply raw는 보존되나 nonce intent는 facts/candidate path만 보존한다. 소스나 입력 변경 이후 seal provenance를 복원/검증할 충분한 closure가 없다.
6. `gates`의 sign/pay/forge/join0은 상수 기록이다. 실제 fake endpoint complete 경계는 실행했으나 상수만으로 전체 0-call 관측이 증명되지는 않는다.
7. client 및 Parent 준비 exact usable argv 인계 불완전: 준비 CLI가 없다. client 파일은 D-relative 전체 경로로 지정해야 한다: `<ROOT>/.venv/Scripts/python.exe -I <D>/SALE_NATIVE_OPUS_20261201/native_offer_approval_client.py`. 이것은 후속 검증/승인/restart 후에만 사용하고 지금 호출하지 말 것.

## 변경 파일 SHA256
- decision_transport_launch.py: 76e252b7f2dd0b91600ffa460dc4b246e6c39089d2ee99582ab4e6616c416cea
- native_offer_approval.py: a814de50a2c2b66cbde84c51147decb988fa57dffd4063cd99d93c2b0606b755
- native_offer_approval_client.py: 7b02e6ba2731f8d05d63b90278f58df1835374cb5d09eccc4375d85b2a3212b8
- test_native_offer_approval.py: 4f01c30d9eb52af277832bbe2c1738b6d5fd79f854dd709e6d0b4c683c3870e0
- 추가 저자 보고서 NATIVE_OFFER_APPROVAL_RECEIPT.ko.md; 이 독립 거절 보고서.

## 준수 실패 및 Parent 후속
- 저자 스스로 금지된 `git diff --stat` 1회를 공개했다. 추가 git 실행하지 않았다.
- 최초 Write 이전 tool invocation은 6회였다(첫 Write는 7번째). 실제 CLI num_turns18과 assistant stream event 수는 별개다. 요청한 6turn 첫 edit 준수는 입증되지 않았다.
- 소스/route만 바뀌었다. source manifest/route approval/actor/cron/tunnel/SDK/frozen/financial authority/DB/nonce/counter를 이 검증에서 갱신하지 않았다. 현재 publication=false/HOLD와 buying pause/UNKNOWN을 유지한다. 금융 DB의 실시간 byte 불변은 동시 live writer가 있어 이 작업에서 재주장하지 않는다.
- Parent는 이 후보를 승인/배포하지 말고 위 누락을 좁은 후속 저자 작업으로 해결해야 한다. 1회 CLI/18turn/$2 제한을 소진했으므로 임의 추가 저자 호출이나 Hermes 대리 substantive 수정은 하지 않았다. Parent full combined rerun은 이제 owned dt/source edits 종료 후 가능하나 본 경로의 acceptance는 REJECT다.
