# Week 13 · 거래 정산과 환불

Round 4 가게의 오프라인 상품 사례를 수업용 미니앱의 `/api/chat`에 연결했다. 재현 스크립트는 미니앱의 실제 ASGI 라우트를 통해 견적을 요청하고, 응답에 나온 offer ID를 수락한 후 같은 offer ID로 환불을 요청한다. 가게 사례는 SKU `G3314c8d9`, B등급, 5,700 크레딧이며, 판매자 응답은 `run_trade.py`의 결정적 실습 어댑터가 만든다.

| 제출 증거 | 위치 |
| --- | --- |
| 협상 합의, 계약 wrapper, 라우팅, 정산 장부와 플랫폼 이벤트 | [거래 JSONL 1–5행](logs/trade-and-refund.jsonl#L1-L5) |
| 반대 장부 항목, `refunded` 이벤트, 거래 전과 환불 후 잔고 비교 | [같은 JSONL 6–8행](logs/trade-and-refund.jsonl#L6-L8) |
| 독립 재생 출력과 테스트 결과 | [replay](logs/week13-replay.txt) · [tests](logs/week13-tests.txt) |
| 결제 위임과 계약 스키마 | [mandate.json](mandate.json) · [contract.schema.json](contract.schema.json) |
| 실행 과정과 폐기한 시도 | [Recorder](RECORDER.md) |

## 실행

저장소 루트에서 시작한다. Python 3.11로 검증했다.

```sh
cd submissions/26510121/week-13
python -m pip install -r requirements.txt
python -B verify.py logs/trade-and-refund.jsonl
python -B run_trade.py logs/reproduced.jsonl
python -B verify.py logs/reproduced.jsonl
python -B -m unittest -v test_week13
```

재현 시 거래 ID·해시·시각이 새로 생성된다. 새 로그 파일 이름을 사용한다. 동일한 이름으로 재실행하면 프로그램이 기존 파일을 보존한 채 종료한다. 검증기 자체는 Python 표준 라이브러리만으로 실행되며 제출 JSONL에 포함된 mandate를 읽는다.

한도 초과에 대한 콘솔 승인 흐름은 `python -B run_trade.py logs/confirm-demo.jsonl --confirm`으로 실행한다. `y`는 정산과 환불을 계속하고 `n`은 결제 거절을 기록한다. 미니앱을 직접 열려면 `python -B run_trade.py logs/manual-demo.jsonl --serve`를 실행하고 로컬의 `http://127.0.0.1:8783`에 접속한다. 채팅에 `quote G3314c8d9 6000`을 입력한 뒤 답변에 나온 ID로 `accept <offer_id>`, `refund <offer_id>`를 차례로 보낸다.

## 장부 검산

| 계정 | 정산 기록 | 환불 시 추가한 역분개 | 환불 후 잔고 |
| --- | ---: | ---: | ---: |
| 유저 | -5,700 | +5,700 | 0 |
| 판매자 | +5,529 | -5,529 | 0 |
| 플랫폼 | +171 | -171 | 0 |
| 합계 | 0 | 0 | 0 |

유저 `0 == 0`, 판매자 `0 == 0`. 환불 이벤트는 원 계약 ID와 해시를 참조하며, 테스트는 환불 전 로그가 환불 후 로그의 동일한 바이트 접두부인지 검사한다. 재생기는 계약 인증, 결제 라우팅, 플랫폼 이벤트 HMAC, 장부 산식과 상태 전이를 독립적으로 확인한다. 변조 테스트는 로그 연결 해시를 다시 계산한 뒤에도 계약 금액, 플랫폼 태그 또는 환불 항목 변경이 검출되는지 확인한다.

## 실습 범위

이 제출물은 기존 Round 4 상품 사례와 수업용 미니앱 채팅 라우트를 이용한 오프라인 실습이다. 협상은 단일 상품·견적·수락으로 제한했고, 운영 중인 가게 에이전트나 시장에 연결하지 않았다. 결제와 역분개는 모의 원장 내에서 이루어졌다. 계약과 이벤트에 쓰이는 HMAC 키는 공개 실습 값으로, 제3자가 예제를 재계산할 수 있다. 공개 값이므로 운영 환경에서 발행 주체를 증명하는 용도로 사용할 수 없다. [Week 13 실습과 과제](https://github.com/Q00/ai-agent-engineering-101/blob/main/week-13.html#L585-L713)
