# Hermes 운영 문구: 실패 연구 세션 매일 교대

종훈 님 결정(11/30): 실패 연구 세션은 하루에 하나. 정기 반영은 09시·21시 그대로이고, 매일 09시에 전날 세션을 닫고 새 세션을 연다.

## 하루 흐름

| 시각 | 할 일 | 누가 |
|---|---|---|
| 21:00 | 정기 반영. 끝에 `failure-lab/HANDOFF-lab.md`의 '상태'·'미결'을 갱신하고 `daily_check.py`로 스스로 확인한 뒤 "넘길 준비 됨"으로 보고 | 그날 세션 |
| 09:00 ① | `/opt/homebrew/bin/python3.15 failure-lab/daily_check.py --full` 실행 | Hermes |
| 09:00 ② | 결과가 모두 OK면 전날 세션을 done으로 닫는다. FAIL이 있으면 닫되, 새 세션 첫 지시에 FAIL 줄을 그대로 붙인다 | Hermes |
| 09:00 ③ | 새 세션을 열고 아래 첫 지시를 보낸다. 그 지시 안에서 09시 정기 반영까지 한다 | Hermes |

done은 세션이 "끝났다"고 말한 것으로 정하지 않고 `daily_check.py` 결과로 정한다. 이 연구에서 반복된 실패가 "done 보고 ≠ 실제 기록"이었다.

## 09시 새 세션 첫 지시 (그대로 붙여 보냄)

```text
[실패 연구 — 새 세션 MM/DD 09:00] 작업 폴더는 ~/Developer/ai-agent-engineering-101-round4/submissions/26510126/round-4.
먼저 failure-lab/HANDOFF-lab.md와 failure-lab/README.md를 읽게. 그다음 /opt/homebrew/bin/python3.15 failure-lab/daily_check.py --full 을 돌리고 결과를 한 줄로 알려 주게.
(daily_check FAIL 줄이 있으면 여기 붙임: …) FAIL이 있으면 그 차이를 먼저 메우게.
이어서 정기 반영: failure-lab/inbox.md에서 [반영 표시가 없는 줄을 extract.py 규칙·지정 사례로 반영하고 '지금 기준'을 갱신하라. 반영한 줄 앞에 [반영 MM/DD]. 474 스냅샷과 failure-lab/gen1-final/은 바꾸지 마라. 규칙은 이전과 같다: 가게 파일·도구·goal 수정, 재시작, 넛지·채팅, 커밋 금지, 쓰기는 failure-lab/ 안에서만. 끝나면 HANDOFF-lab.md의 상태 블록을 갱신하고, 마지막 답에 새 사건 수·유형만 짧게.
```

## 21시 정기 반영 지시에 덧붙일 한 줄

```text
이번이 오늘 마지막 반영일세. 끝나면 HANDOFF-lab.md의 상태·미결을 갱신하고 daily_check.py를 돌려 모두 OK인지 확인한 뒤 "넘길 준비 됨"으로 답하게.
```

## 예외

- 큰 구조 변경(추출기 재구성, 경로 이동 등)이나 대화 요약이 일어난 세션은 그 회차가 끝나면 시각과 상관없이 바로 넘긴다. 순서는 위와 같다.
- 21시 반영이 09시까지 끝나지 않았으면 닫지 말고, 끝난 뒤 위 순서로 넘긴다.
- `daily_check.py`는 파일을 쓰지 않는다. `--full`은 474 스냅샷 재현을 위해 임시 폴더에만 쓴다.
