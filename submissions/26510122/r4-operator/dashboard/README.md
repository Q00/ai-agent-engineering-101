# R4 문의·매입·정산 대시보드

기존 로컬 대시보드에 `/r4` 화면과 `/api/r4/tracking` GET API를 추가합니다.
기존 R3 정적 화면과 API는 원래 서버의 Handler에 위임합니다.
운영 매매 서버와 별도 프로세스이며 모델 호출, 시장 API 호출, 서명, 예약,
매입, 송금, 환불, DB 변경을 하지 않습니다. 새 예약 작업도 만들지 않습니다.

## 실행

이 디렉터리를 `r4-operator/dashboard`에 놓고 기존 운영 환경의 Python으로 실행합니다.
경로는 CLI로 전달하며 사용자명이나 홈 디렉터리를 코드에 고정하지 않습니다.

```sh
OP=/absolute/path/to/submissions/26510122/r4-operator
LEGACY=/absolute/path/to/week-08
"$OP/.venv/bin/python" -B "$OP/dashboard/server.py" \
  --operator "$OP" --legacy-runtime "$LEGACY" --port 8765
```

접속: `http://localhost:8765/r4`

기존 `outseop-market-dashboard.service`의 ExecStart만 이 명령으로 바꿉니다.
운영 R4 서비스, 터널, 워커, 매입 타이머는 재시작하지 않습니다.
기존 dashboard unit의 drop-in에만 명령을 추가하면 해당 drop-in을 되돌려
원래 R3 화면으로 복귀할 수 있습니다. R3 소스는 수정하지 않습니다.

## 화면과 집계

- 1·6·24·72시간을 직전 동일 길이의 기간과 비교합니다. 시간은 KST입니다.
- 문의·제안은 문의 시작 시각, 결제서는 sale.created, 정산은 sale.settled 기준입니다.
  따라서 이 숫자를 같은 고객 집단의 전환율로 계산하지 않습니다.
- 기존 검증된 trace reader로 운영자 점검을 제외합니다. 수요 DB exclusions도 적용합니다.
  `evidence/20261126-buyer-conversion/measure_conversion_readonly.py`와 그 모듈 의존성이 필요합니다.
- `verified_public_renderer`라도 selected_count=0이면 상품 제안으로 잡지 않습니다.
  전체 조회 범위가 확인된 경우만 ‘재고 후보 없음’으로 구분합니다.
- 조건부 보류, 검증 불가, 일반 문구 응답, 실제 상품 제안을 구분합니다.
- 문의 상세에는 native 수요 해석의 품목과 조건을 보여줍니다. 원문 고객 대화,
  지갑 주소, 결제권, JWT, 송금 식별자는 API 응답에 포함하지 않습니다.
- 현재 재고는 공개 제안 스냅샷입니다. 상품명 정규화 후 문자열 포함 여부만
  비교하므로 ‘관련 후보’이며 의미나 가격·보증·유통기한 조건 충족 판정이 아닙니다.
- 요청어가 일치하고 문의 이후에 만들어진 stock_plan의 lexical_choices를
  매입 계획 연결 후보로만 표시합니다. 그 plan_id + sku의 intent 상태를 붙이되
  특정 문의 때문에 매입됐다고 단정하지 않습니다. 최근 계획은 최대 300개입니다.
- 문의와 같은 고객의 정산을 직접 잇는 키가 현재 없어 ‘미연결’로 표시합니다.
  대시보드 작업으로 운영 DB 스키마나 이벤트 기록 경로를 변경하지 않습니다.
- 탐색 대상은 기존 customer_demand 도구의 no_match + 조건 기록 없음 규칙입니다.
  조건이 있는 문의도 통계에 포함되지만 이 탐색 규칙에서는 빠질 수 있습니다.
- 재무 값은 가장 최근 native stock_plan에 기록된 판단값입니다. 기록 시각을
  표시하고 15분이 지나면 경고합니다. 새로운 재무 의사결정을 대신하지 않습니다.
- 판매가−원가는 장부 지표입니다. 실제 송금·가스·마일리지·보관료 대조를
  이 대시보드가 수행하지 않으므로 실제 순이익은 ‘미검증’입니다.

## 안전·갱신

모든 SQLite 연결은 `mode=ro`, `query_only=ON`, 명시적 읽기 트랜잭션입니다.
잘못된 경로에서 빈 DB를 만들지 않습니다. 파일·로그를 읽고 캐시는 메모리에만 둡니다.
수집 주기는 요청 시 최대 30초에 한 번이며 화면은 30초 간격으로 갱신합니다.
새 소스 읽기에 실패하면 해당 지표를 0으로 오인하지 않도록 ‘—’와 경고를 표시합니다.
전체 API 오류 시 화면은 마지막 성공한 기록과 실패 안내를 유지합니다.

127.0.0.1에만 bind하고 Host·Origin·cross-site 요청을 제한합니다.
공개 인터넷에 연결하지 않습니다. 원격 접근이 필요하면 사용자 승인한 tailnet의
Tailscale Serve 프록시만 사용하고 `--allow-host <정확한 MagicDNS 호스트명>`을
대시보드 실행 인자에 추가합니다. 와일드카드나 전체 네트워크 bind는 쓰지 않습니다.
기존 R3 Handler는 원격 호스트를 허용하지 않으므로 원격에서는 R4 화면만 사용합니다.

Windows에 Tailscale이 있고 localhost:8765가 WSL로 전달되는 환경에서:

```powershell
tailscale serve --bg --http=8766 http://127.0.0.1:8765
tailscale serve status
```

CLI가 알려준 `http://<MagicDNS>:8766/r4`에서 봅니다. 같은 tailnet 접속과
기존 ACL이 필요합니다. HTTP 모드도 Tailscale 전송 경로로 접근하며 Funnel은
사용하지 않습니다. 이 프록시만 끄려면 `tailscale serve --http=8766 off`를
사용합니다. 다른 Serve 설정을 지우는 reset은 사용하지 않습니다.

## 검증

```sh
cd "$OP/dashboard"
"$OP/.venv/bin/python" -B -m unittest -v test_dashboard
node --check app.js
```

회귀 검증은 빈 후보 오집계, 조건 보류, 조회 범위 미확인, 모델 오류 후 회복,
결제서와 정산의 차이, 시간 경계, 현재 관련 후보의 의미, 운영자 제외,
소스 장애 시 미확인 표시, 비공개 필드 제거와 실제 DB 쓰기 차단을 확인합니다.
HTTP와 실제 브라우저 조작 검증은 별도로 수행합니다. 이 화면의 통과가
실제 판매 성공이나 고객별 정산 추적 완성을 의미하지 않습니다.

## 소개 서비스와 대화

`/r4#referrals`에서 누적 협력샵·소개·청구·입금을 따로 봅니다. 대화는 선택 기간이며 기본은 실제 대화만 표시합니다. 일반 문의의 상세 아래에도 실제 요청과 응답이 있습니다. 금융 권리·서명·연락처는 마스킹하고, 기존 원본 로그는 수정하지 않습니다. 장부 미확인과 0건을 구분합니다. 현재 광고는 보류입니다.

`test_referrals.py`를 기존 검사와 함께 실행합니다. 대시보드 패키지는 새 이름으로 고정하며 `dialogue_privacy.py`는 호스트의 같은 정책과 해시가 일치해야 합니다. 기존 소개 Task에서 보존되지 않은 중간 응답·시각은 만들어 내지 않습니다.
