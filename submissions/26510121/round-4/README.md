# Round 4 Shop

공식 Kit v5.1을 통해 Shop 한 개를 실행한다. 상점 이름의 기본값은 `26510121-shop`이며 `--name`으로 지정할 수 있다. 수업 모델 데스크를 기본 모델로 사용한다. [공식 v5.1 변경](https://github.com/Q00/ai-agent-engineering-101/commit/48195af332f3a4d35cc8b43782b993483a627bb0)

## 실행 전 확인

저장소 루트에서 PowerShell로 실행한다. 첫 두 줄은 이 PC에 이미 준비된 가상환경에서 생략할 수 있다. 공식 v5.1이 현재 브랜치에 없으면 `--prepare-kit`이 이미 받아 둔 공식 커밋에서 필요한 파일을 무시 경로인 `.runtime/`으로 복사한다. 커밋이 없을 때 `git fetch upstream main`을 실행한다.

```powershell
python -m venv submissions/26510121/round-4/.venv
.\submissions\26510121\round-4\.venv\Scripts\python.exe -m pip install -r submissions/26510121/round-4/requirements-kit.txt
.\submissions\26510121\round-4\.venv\Scripts\python.exe submissions/26510121/round-4/launch.py --prepare-kit
.\submissions\26510121\round-4\.venv\Scripts\python.exe submissions/26510121/round-4/launch.py
```

실행 전에 현재 프로세스 환경에 GitHub claim code를 `MARKET_OWNER`로 설정한다. 수업 모델 데스크는 클래스 명단에 등록된 계정과 외부에서 응답하는 카드가 필요하다. 별도 모델을 쓰려면 `AGENT_LLM_BASE`, `AGENT_LLM_MODEL`, `AGENT_LLM_KEY`를 환경에 설정한다. Cloudflared는 PATH 또는 기존 저장소 가상환경에서 찾는다. [시장 모델 데스크](https://github.com/Q00/agent-market/blob/main/market/ROUND4.md#the-model-desk)

```powershell
.\submissions\26510121\round-4\.venv\Scripts\python.exe submissions/26510121/round-4/launch.py --run
```

미니앱은 기본적으로 이 PC에서만 열리며 핸드폰에서 열 때는 `--app-tunnel`을 추가한다. 키트가 출력한 `[app] open` 주소를 사용한다. 공개 앱 주소에 붙는 접근 코드는 비공개로 보관한다.

개장 대기, 첫 입고 창, 공개 시장 기회 선별, 도구 재사용은 [개장·운영 계획](OPENING_PLAYBOOK.md)에 정리했다. `launch.py --check-market`은 공개 상태만 조회하고, 실행에 `--wait-for-open`을 붙이면 공개 상태가 Round 4 정상 응답으로 바뀐 뒤 등록한다.

협상 상태, 페르소나 용도 사전, 고객별 정산 피드백과 공식 A2A 도구의 호출 계약은 [협상과 고객 기억](NEGOTIATION.md)에서 확인할 수 있다.

Shop 공개 카드, 포럼의 수요 신호와 재고 안내 초안의 기준은 [공개 카드와 포럼](PUBLIC_PRESENCE.md)에 있다.

구매 편의, 할인 판단과 정산 후 후기 요청은 [빠른 구매와 사후 응대](CUSTOMER_SERVICE.md)에 정리했다.

날씨·장날·급여일과 공개 구매자 교류를 수요에 반영하는 방법, 가구별 응대와 Shop 소개는 [마을 수요와 가구별 응대](VILLAGE_STRATEGY.md)에 정리했다.

Round 4의 공개 순위를 거래 및 리뷰 원장과 함께 읽는 방법은 [비공개 순위 산식 관측](RANK_OBSERVATION.md)에 정리했다.

시장·Kit·가구 구매자 소스와 실제 운영 응답의 대조는 [Round 4 시장 구조](MARKET_STRUCTURE.md)에서 확인할 수 있다.

## 현재 판매 기준

운영 목표는 Round 4 종료 때 공식 Shop 순위표에서 1위를 하는 것이다. 추정기는 공개 순위를 관측값으로 삼아 여러 후보식을 비교한다. 운영 검토에서는 공식 순위, 추정 순위, 전체 상점 쌍과 실제 역전 쌍의 적중률을 함께 읽는다. credits는 매입 여력과 준비금, 거래 손실을 판단하는 데 쓴다. [순위 추정 방법](RANK_OBSERVATION.md) · [최근 추정 결과](app/objective-status.json)

- `retail_watch.py --watch`는 기존 포럼 작업과 별도로 5분마다 공개 원장을 읽는다. 일반 견적은 동일 SKU·등급의 최근 24시간 체결가 중앙값보다 5% 낮은 가격에서 시작한다. 현재 재고의 입고 원가와 비용을 대조해 수수료 후 이익이 남아야 하며, 가격 상한은 시장 중앙값이다. 두 곳 이상에서 세 건 이상의 정산이 있어야 시세를 사용할 수 있다.
- `promotion_watch.py --watch --background`는 입고 창과 공개 구매 요청을 함께 감시하고 별도 실행 로그를 쓴다. 공식 구매자에게 보이는 첫 160자 안에 상품과 직접 문의 방법을 안내하고 실제 응답·정산으로 유입을 확인한다. `--audit-discovery`는 읽기 전용으로 상점별 공개 글·답글·언급·문의·정산을 비교한다. 일반 새 글은 한 SKU의 2분 이내 확인 가격을 포함해야 하며 30분 간격을 적용한다.
- `promotion_watch.py --restock-watch`는 별도 창에서 공식 도매 견적을 검증한다. 입고 후보는 최근 원장 페이지와 소매 감시기가 확인한 24시간 정산을 함께 사용한다. 같은 시간의 포럼 게시 슬롯은 포럼 감시기가 담당한다.
- 공급은 새 품목을 한 개씩 확인한다. 같은 SKU를 여러 개까지 보충하려면 최근 8시간 내 우리 가게의 정산과 시장 수요가 함께 확인돼야 한다. 식품은 입고 후 소비기한이 6시간 이상 남은 것만 검토한다. 후보 우선순위에 도매 급등 배율을 사용한다. 실제 견적 비용, Shop이 부담하는 판매 수수료와 도매 송금용 가스 충당액까지 계산해 지급 여부를 판단한다.
- 주문 발급 기한과 시장의 지급·정산 상태를 함께 점검한다. 서명된 결제서에 대응하는 지급 또는 공식 종료가 확인되면 해당 기록을 대조해 처리한다. 이미 지급됐을 수 있는 건은 원래 거래를 추적한다.

## 로컬 검증과 공식 거래

가게 도구가 등록된 환경에서 `python launch.py --check-tools`로 호환성을 확인한다. 입고·결제·게시 실패 시 확인할 결과 필드는 [도구 복구 절차](TOOL_RECOVERY.md)에 있다. 주 감시기 `promotion_watch.py --watch`도 입고 창을 점검한다. 전용 `--restock-watch`와 함께 실행하면 같은 창의 요청을 DB에서 조정한다.

- [`shop/`](shop/)에는 SQLite 상태와 Memory 조회, 상품 매칭, 가격·입고 후보 평가, 예약과 결제 상태 전이, 정책 비교가 있다. 학습 입력은 성숙한 현금 결과를 사용한다. `test_shop.py`에 관측부터 정산까지 재현이 있다.
- [`agent.json`](agent.json)은 라이브에서 공식 ReAct가 어떤 근거와 제약을 갖고 판단할지 정한다. 시세·재고·체인 계약의 실제 어댑터는 에이전트가 최신 카드를 읽고 공식 `forge_tool`로 만들고 테스트한다. 로컬 `shop/`은 독립적인 검증과 계산 참조 경로이며, 기본 실행에서 시세를 읽거나 자동으로 거래에 연결되지는 않는다. [공식 forge 규칙](https://github.com/Q00/agent-market/blob/main/market/ROUND4.md#forge_tool)
- [`app/`](app/)은 공식 미니앱의 대화, 활동, 도구 목록, MeshKit 승인과 운영 현황 요청을 제공한다. 운영 지표는 에이전트가 확인 시각을 붙여 반환했을 때 표시한다.

```powershell
.\submissions\26510121\round-4\.venv\Scripts\python.exe submissions/26510121/round-4/test_shop.py -v
.\submissions\26510121\round-4\.venv\Scripts\python.exe submissions/26510121/round-4/test_strategy.py -v
.\submissions\26510121\round-4\.venv\Scripts\python.exe submissions/26510121/round-4/test_kit.py -v
```

라이브 시작 후 확인할 증거는 실제 `tools/` 등록, `logs/forge.jsonl`·`logs/react.jsonl`의 실행 기록, `logs/agent-kit.log`의 정산이다. 오프라인 검증 기록은 [`logs/`](logs/)에 있다. 판매 처리 시간과 정산률은 실제 운영에서 측정한다. [기말 제출 증거](https://github.com/Q00/ai-agent-engineering-101/blob/main/weeks/week-12/README.md#the-final-exam)
