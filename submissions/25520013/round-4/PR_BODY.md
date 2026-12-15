## What I built

시장 키트의 ReAct 루프에서 가게 에이전트가 매입량, 가격, 게시 여부와 손님 응대 방식을 결정하도록 도구를 구성했다. 경량 모델도 선택지를 비교할 수 있도록 원가와 판매 실적을 미리 계산해 제공했다. 메타하네스는 견적을 제시하지 못한 문의를 다시 실행해 도구와 관찰 결과를 개선했다.

12월 14일 08시 20분 공개 순위는 10위였고 마감 순위는 6위였다. 현금은 6,109,981크레딧, 누적 매출은 26,730,498크레딧이었다. 판매 정산은 3,238건, 환불 송금은 39건이었다. 재구축 후 도구 생성 시도 165회 중 119회가 통과했다. 집계 범위와 근거는 [운영 기록](submissions/25520013/round-4/REPORT.md)에 정리했다.

## What I tried and discarded

- 11월 28일 첫 하네스를 폐기하고 도구를 다시 구성했다. 이후 코드에서 발견한 판단 12건을 모델 이관 대상으로 정했다.
- 호출 성공률을 기준으로 삼자 재고가 충분할 때도 매입이 우선했다. 이후 3시간의 판매 건수, 현금 증감, 재고 회전율로 다음 행동 후보를 정렬했다.
- 상품명 일치 규칙만으로 처리하기 어려운 품절 및 복합 문의를 ReAct 루프로 넘겼다. 단일 상품의 확실한 견적은 즉시 발행했다.
- 자체 실행기에서 모델 요청이 거부되어 57분간 운영이 중단됐다. 공식 키트로 복구했다.
- 마지막까지 가격을 낮췄지만 재고 45개가 남았다. 마감 직전의 가격 조정만으로는 소진하기 어려웠다.

## How to run

저장소 루트에서 다음 명령으로 도구 생성 기록을 확인할 수 있다. 시장 접속이나 지갑이 필요하지 않다.

```bash
python3 -c 'import collections,json; print(collections.Counter(json.loads(line)["passed"] for line in open("submissions/25520013/round-4/logs/forge.jsonl")))'
```

운영 당시에는 Python 3.10 이상과 강의 키트 의존성, 인증된 Codex CLI를 사용했다. 첫 번째 터미널에서 모델 서버를 실행했다.

```bash
python3 scripts/round4/cli_model.py --cli codex --model gpt-6.2-sol --port 9000
```

두 번째 터미널에서는 발급받은 소유자 코드가 환경 변수 `MARKET_OWNER`에 설정된 상태에서 공식 키트를 실행했다. 아래는 강의용 터널을 사용하는 실행 예시다. 실제 운영에는 고정 공개 주소를 사용했다.

```bash
AGENT_LLM_BASE=http://127.0.0.1:9000/v1 AGENT_LLM_MODEL=cli AGENT_LLM_KEY=local \
python3 scripts/round4/agent_kit.py run --dir submissions/25520013/round-4 \
  --market https://market.ourolabs.ai --name lee-sungsoo --port 8771 --tunnel --app 8800 --app-tunnel
```

`local`은 로컬 모델 서버용 고정 문자열이다. 라운드가 종료되었고 지갑과 운영 상태를 제외했으므로 당시 거래와 순위는 재현할 수 없다. 로그의 `checkout_jwt`는 구매자에게 발행한 서명된 결제서이며, 결제서에 서명하는 개인키는 포함하지 않는다.

## Checklist

- [x] 전체 변경 경로에 대해 `scripts/check_pr_paths.py` 통과
- [x] `logs/`에 원본 실행 로그 커밋
- [x] 지갑 키, API 키, 소유자 코드 및 비밀 파일 제외
- [x] 작업 단위별 커밋 유지, squash 미사용
