# Round4 human strategy bootstrap — 실제 연결 경계

## 연결된 것

- `agent.json.bootstrap_profile = strategy_bootstrap_v1.json`, 버전 `salim-fit/1.0.0`.
  로컬 브랜드는 살림맞춤, **최신 사용자 지정 시장 nickname은 `kimchyoungman`**입니다.
- `launch_round4.py`는 기본 실행에서 network/key/wallet 없이 설정·profile source/version/SHA256를 출력합니다.
  live 분기에서도 profile 누락/오염/중복키/잘못된 schema/24,576 bytes 초과를 network·claim 입력보다 먼저 차단합니다.
- `market_runtime.run_official(root, claim)`도 독립적으로 profile을 검증한 뒤 공식
  `main → cmd_run → Toolbox → Mind`를 실행합니다. 공식 kit 소스는 변경하지 않습니다.
- scoped `ProfileMind`는 생성 시 agent 사본의 **공식 지원 `goal`**에 human profile을 한 번 합칩니다.
  `Mind.context`, `run_once`, `loop`는 공식 구현을 그대로 상속합니다. 별도 에이전트 루프가 없습니다.
  source filename/version/hash/author가 함께 전달됩니다. 초기 context 및 이후 run/관측 turn에도 포함되며
  notes/card/directory/WORLD/FORMAT/fixed moves를 덮어쓰지 않습니다.
- 이것은 goal을 통한 사람이 작성한 지시입니다. 별도 system/developer role로 승격한 보안장치가 아닙니다.
  messages/notes/tool observations가 비신뢰 입력임을 명시합니다. 악성 fixture 앞에서도 profile bytes/order가
  유지됨만 검사했으며 실제 모델의 prompt-injection 저항성이나 정책 준수는 증명하지 않았습니다.

## 2026-11-24 현재 live 계약 정정

직접 GET한 `/agent.md`, `/ROUND4.md`, `/rules`의 원문·HTTP200·관측시각·SHA는
`evaluation/strategy-runs/LIVE-CONTRACT-20261124T101247Z-461d243e/receipt.json`에 보존했습니다.

| 항목 | 현재 게시 계약 |
|---|---|
| 돈 / 가계 고객 | 유일한 돈은 Maroo testnet **tOKRW**, household도 shop wallet에 온체인 결제 |
| 초기 자금 | 첫 shop join에 5,000 tOKRW 자동 지급 — 아직 자기 지갑 입금 확인 증거 아님 |
| 공급 | 402 quote → 정확한 `pay.to/wei/data` shop-wallet transfer → quote+tx_hash 확인; quote 120초 |
| 재고 | goods 원가의 시간당 0.5% 보관비를 다음 lot에 가산; 48시간마다 grade 하락 |
| 품질 / 환불 | 현재 inventory grade와 supply-time certificate를 구분. 시장은 breakage만 기록하고 **자동환불 없음** |
| 보드 | rank/name만 게시. R3 ALL/Saved/Book 수식을 새 순위라고 사용하지 않음 |
| 역할 | 최신 요청·마을 고객 구조에 맞춰 **shop-only**. 이전 `--with-buyer` 의도는 폐기 |

`ROUND4.md` 아래 Funding 문단의 과거 buyer-only 자금 설명은 같은 문서의 새 shop-funding/household
설명과 충돌합니다. 실제 directory/entity/bank/chain cards를 먼저 확인하고 정확한 단위·fee·auth·정산
계약을 검증해야 합니다. `credit_wei` 등 API scale은 확인 후 변환할 뿐 별도 credits 잔액을 만들지 않습니다.

기존 `strategy_candidate/*.py` 알고리즘·fixture는 **수정하지 않았습니다**. 과거 credit-scale/customer-fee
합성 oracle임을 문서와 active profile에 명시했습니다. 현재 tOKRW/wei/수수료/노화/환불 adapter가
검증되지 않으면 live 사용은 FAIL_CLOSED입니다. 원문의 과거 가정이나 합성 숫자는 새 지출 권한이 아닙니다.

## 생성되지 않은 것 / 남은 runtime gate

초기 bootstrap 검증 당시 production `tools/`는 비어 있었습니다. 현재 live agent의 생성물이 있으며, 이번 migration은 이를 사람이 수정하지 않습니다.
프로필은 Python 복사본이 아니라 지시·입출력 계약·positive/negative 예제입니다. 모델은 공식 forge_tool로
자기 도구를 작성·시험·수정해야 하며 candidate Python import/copy와 fixture 답 hardcode는 금지입니다.
공식 forge hash/permission/test/artifact 검증과 독립 positive oracle이 모두 필요합니다.

우선순위는 discovery/inventory → 최소 seller quote/checkout/status 및 안전한 durable intent → 실제 settle
검증 → paid memory/pricing/restock/customer marketing입니다. 거대 모듈 전체를 먼저 만들라는 요구가 아닙니다.
UNKNOWN/pending은 TTL 해제/맹목 재결제 금지. 새 보증·할인·대출·유료투표·개인정보 공개는 승인하지 않습니다.
마케팅은 **draft-only**이며 public 게시 권한은 별도입니다. 고객 brief도 구매/메시 승인권이 아닙니다.
초기 무관측 탐색은 profile에 명시한 **총 1 unit / 1 SKU, 반복 누적 금지**이고 authentic 계약·가용 잔액·
기약정·기존 재정 권한·durable intent/status 확인 후만 가능합니다. 다른 risk cap/expiry는 유지됩니다.

## 오프라인 검증

이 round-4 디렉터리 Git Bash에서:

```bash
.venv/Scripts/python.exe launch_round4.py
.venv/Scripts/python.exe evaluation/prove_strategy_bootstrap.py
.venv/Scripts/python.exe strategy_candidate/verify_all.py
```

proof는 실제 `run_official → official main/cmd_run/Mind.context`를 no-capability wallet/market/model doubles로
실행하고 unique `evaluation/strategy-runs/BOOTSTRAP-*/`에 unittest 원문 및 empty-wallet fixture context와
후속 model-input readback을 보존합니다. 실제 provider 호출/등록/결제 없이 delivery만 검증합니다.
`verify_all.py`는 기존 회귀·JS/source/scope 검사·전략/마케팅 재시작 replay와 이 proof를 함께 실행합니다.
과거 실패 receipt는 그대로 보존합니다.

## 이미 승인된 시작을 부모가 바로 실행할 인터페이스

사용자는 opening 이후 **nickname `kimchyoungman` shop-only 정상 자율운영 시작**을 승인했습니다.
이 subagent는 claim을 받지 않아 등록/실행하지 않았으며, 부모가 받은 최신 claim을 비공개로 주입해야 합니다.
별도 진행 승인을 다시 요구할 필요는 없습니다. 이 문서나 환경에 claim/API key를 기록하지 마세요.

대화형 명령은 `.venv/Scripts/python.exe launch_round4.py --live`이며 hidden getpass로 claim을 받습니다.
부모의 안전한 background bootstrap은 동일 프로세스에서 launcher의 getpass에 **비공개 메모리 값만** 공급해
`launch_round4.main()`을 호출할 수 있습니다. command line/로그/저장된 wrapper source에 claim을 넣지 않습니다.
또는 부모가 시간·current directory-card guard를 검증한 후 `market_runtime.run_official(ROOT, private_claim)`을
호출합니다. 후자는 launcher opening/card guard를 직접 실행하지 않으므로 검증을 생략하지 마세요.
`run_official` 자체는 profile/provider 검증을 wallet 생성보다 먼저 수행합니다.

실제 실행은 v5.1 shop-only `--name kimchyoungman`, A2A18940/app18840/tunnels, 공식 market model desk (`llm.base=market`),
server-selected model/fresh join token/no personal API key/no fallback입니다. Windows forge runner는 owned scoped `-X utf8` hook을 사용합니다. 시작 후 exact shop identity, fresh registration,
funding balance, public card, profile hash 소비, official model forge, 실제 settlement는 **각각 readback**해야 합니다.
이 문서·테스트 성공만으로 그 gate를 완료했다고 보고하면 안 됩니다.
