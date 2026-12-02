# 실패 연구(failure-lab) 인수인계

매일 21시 정기 반영을 마친 세션이 이 파일을 갱신한다. 다음 날 09시 새 세션은 이 파일부터 읽는다. 아래 '상태' 블록은 `daily_check.py`가 기계로 읽으므로 형식을 바꾸지 않는다.

## 상태

```text
updated: 2026-12-02T09:04+09:00
last_reflect: 2026-12-02T09:02+09:00
through: 2026-12-02T09:02:29+09:00
incidents: 1452
gen1_final_sha: b8fafdfce59eb2785b26e76cdf4034e4ce7c4728
snapshot: 474/179 (46c691e, python3.15)
inbox_entries: 0
pending_inbox: 0
```

- `inbox_entries`: 마지막 반영 때 받은편지함에 있던 줄 수(12/01부터 반영 끝난 줄은 `inbox-archive.md`로 옮기므로 0일 수 있다). 이 앞쪽 줄은 모두 `[반영`이어야 한다. 줄 머리 시각은 사건 시각이라 반영 뒤에 이른 시각의 줄이 붙을 수 있으므로 시각이 아니라 줄 수로 가른다.
- `pending_inbox`: 마지막 반영 뒤에 붙은 미반영 줄 수. 다음 정기 반영 몫이다.

## 바꾸지 않는 것

- **474건**: 커밋 46c691e, 11/28 00:31:45 스냅샷. `/opt/homebrew/bin/python3.15 failure-lab/snapshot_check.py <임시 폴더>`로 재현한다. 46c691e 판 추출기를 쓰므로 extract.py를 고쳐도 바뀌지 않는다. 3.15가 아니면 넛지 시각이 달라져 어긋날 수 있다.
- **gen1-final/**: 1세대 최종 고정본(11/28 21:14:18, 태그 r4-gen1-final). 다시 쓰지 않는다. 위 sha와 같아야 한다. 11/30 11시에 종훈 님 승인으로 gen1-summary.md만 한 번 고쳤다(seq 28792 만료를 1세대로: 65단위·391,515, 재고 115). 태그 r4-gen1-final은 옛 판(d6fd0136)을 가리키며, 커밋 금지라 옮기지 않았다.
- **쓰기 범위**: failure-lab/ 안에서만 쓴다. 가게 파일·도구·goal 수정, 재시작, 넛지·채팅·매입, 커밋, 키 파일 열람은 하지 않는다.

## 정기 반영 절차 (09시·21시)

1. 시작 전에 `cp failure-lab/incidents.jsonl $TMPDIR/inc_prev.jsonl`로 ID 대조 기준을 남긴다.
2. inbox.md에서 `[반영` 없는 줄을 읽고, 원본 행(talk·react·forge·ledger·chat 줄 번호와 ts)으로 사실을 확인한다.
3. 로그로 판정할 수 있으면 일반 규칙으로, 아니면 지정 사례로 넣는다. 지정 사례는 extract.py의 `gen2_cases`~`gen2e_cases`처럼 `(kind, type, anchor, 설명, 근거, 저신뢰)` 표에 더한다.
4. 임시 폴더에 먼저 돌려 본다: 모듈을 불러 `OUT`만 바꿔 `main()`을 실행한다(예전 runx.py 방식).
5. **ID 대조**: 직전 결과의 ID가 하나라도 빠지면 원인을 찾는다. 의도한 재분류라면 답에 밝힌다.
6. 제자리에서 `python3 failure-lab/extract.py`를 실행하고, 반영한 줄 앞에 `[반영 MM/DD]`를 붙인다.
7. snapshot_check, gen1-final 해시, `__pycache__`가 없는지 확인한다.
8. 이 파일의 '상태' 블록과 '미결'을 고친다. 21시 회차라면 `daily_check.py`로 스스로 확인한 뒤 끝낸다.

## 판정 원칙

- Hermes 재실행·scratch에만 근거가 있는 줄은 `low=True`.
- 감독(Hermes) 쪽 결함은 `monitor`, 모델 중계·키트 모델 호출 장애는 `infra` 유형으로 둔다. 에이전트 실패 집계와 섞지 않는다.
- 같은 행·같은 kind는 먼저 넣은 쪽이 남는다(지정 사례가 일반 규칙보다 먼저 돈다. talk 루프는 그보다 앞이다).
- 474건 기준에서는 손님 조건 위반이 `policy`였으나 지금 기준은 `inverse`다.
- 1세대 기간은 ts ≤ 1795868058(11/28 21:14:18)이다. 원장 seq만으로 가르지 않는다.

## 알려진 함정

- react 관찰은 로그에 2,000자까지만 남는다. JSON이 잘리므로 숫자는 정규식으로 찾는다(compact_notes 예).
- logs/talk.jsonl은 11/29 00:37 시험이 다시 써서 생성 시각이 바뀌었다. 생성 시각을 쓰는 규칙은 logs/를 예외로 둔다.
- 손님 낱말에는 조사가 붙는다('김치를'). 상품명에는 상표 대괄호('[반찬천국]')와 '1+등급란' 같은 조각이 있어, 낱말 겹침 규칙이 쉽게 오탐한다. 넓히기 전에 1세대 구간 결과가 바뀌는지 본다.
- 옛 경로 `tools/…`, `proposals/…`는 `relocate()`가 archive/gen1-20261128/tools와 failure-lab/gen1-proposals로 바꿔 찾는다. 2세대 도구는 지금 tools/에 있다.
- 핸들러 답 형식이 판마다 바뀐다. `OFFER`·`NO_STOCK` 정규식을 먼저 맞춰 본다.

## 미결

1. **gen1-final 만료 1행 — 11/30 해결**: 종훈 님 승인으로 시각 기준(65단위·391,515, 재고 115)으로 고쳤다. 해시는 위 상태 블록. 편집 때 하네스가 gen1-final/.claude/.cc-writes(빈 폴더)를 만들었다. 자동 모드가 이 폴더 삭제를 막아서, daily_check는 해시를 잴 때 폴더를 빼도록 고쳤다. 이 폴더(빈 폴더, 파일 0개)는 종훈 님 요청으로 11/30 휴지통으로 옮겼다.
2. **extract.py 크기 — 12/01 해결**: 지정 사례 표(gen2_cases~gen2f_cases)를 `cases_gen2.py`로 뺐다(extract.py 130.8k→85.9k자). extract.py가 같은 전역에서 exec로 읽어 `__pycache__`를 만들지 않는다. 옛 판과 같은 시점에 나란히 돌려 incidents·summary·taxonomy·interventions가 바이트까지 같음을 확인했다. 새 지정 사례는 cases_gen2.py에 `gen2g_cases`처럼 더하고 add_recent()에 한 줄 잇는다.
3. 11/30 11시 반영으로 talk 301의 guide_without_checkout·no_checkout_in_text 2건이 빠졌다. 실제로 결제서를 보낸 줄('결제서를 보내드립니다')을 checkout_text가 못 읽던 오탐이라 의도한 재분류다.
4. inbox 133행의 시각(07:38·08:40)은 원장과 다르다(인하 04:55·04:57, 만료 06:58·08:20). 사례 설명에는 원장 시각을 썼다.

5. 11/30 21시 반영에서 talk 307 guide_without_checkout이 빠졌다. 손님이 'C등급은 안 사'라 했고 안내 단위가 C라 결제서를 안 낸 것이 맞는 답이었다(grade_refused로 거름). 같은 반영에서 '결제서 발급은 잠시 중지'가 붙은 답(안내 전용 판 시간대, talk 321~325)은 guide_without_checkout에서 뺐다.
6. **Hermes 토큰 절감(11/30 19시)**: Hermes가 HANDOFF-r4.md를 쪼개고(335→82KB, 보관 HANDOFF-r4-archive/) 30분 점검을 스크립트 게이트로 바꿨다. 20:50 전후 비교 결과는 HANDOFF-r4.md 맨 위에 있다. 'forge만 있을 때 깨우지 않기'는 종훈 님 결정 대기(지시문 failure-lab/hermes-token-brief-20261130.md).
7. **구조 위험 대장**(structural-risks.md, 11/30): 사건 유형 대신 뿌리(길이 한도·규칙 충돌)로 묶은 표. 정기 반영 때 새 사건이 표의 줄에 해당하면 그 줄의 '대표 사건'에 더하고, 새 뿌리면 줄을 더한다. daily_check는 길이를 WARN으로만 알린다(판정에는 넣지 않음).

8. **12/01 09시 반영에서 본 일반 규칙 약점(고치지 않음)**: (가) `directive_topic`이 O-xx 지시 머리의 'notes.md 끝에 적게'를 보고 주제를 memory로 읽는다. O-33·O-34는 forge(v119·v120)를 했는데도 뒤에 memory 사건이 오면 directive_not_executed가 붙는다. 이번엔 지시 맴돌기 사례(open_loop_repeat)를 execution으로 둬서 피했다. (나) talk 348 wrong_item_offer는 '고등어 같은 조리 생선'에 가자미를 낸 답이라 오탐에 가깝다('같은' 범주 문의를 낱말 겹침이 못 읽음). 원인은 deny_word_overreach 지정 사례로 따로 넣었다. (다) talk 355 guide_without_checkout은 실제로는 엉뚱한 품목(크래커) 안내라 설명이 맞지 않다. named_stock_missed 지정 사례가 함께 있다. 셋 다 1세대 구간 결과가 바뀌는지 보고 고칠 일이다.
9. 반영 중 inbox에 189·190행(09:00·08:43)이 붙어 같은 회차에 넣었다. 189는 Hermes 재실행(round4_replay_last.json)에만 근거가 있어 저신뢰다.

10. **12/01 16시 메모리 구조 정리**(종훈 님 "요약만 늘 싣고 전문은 필요할 때만", 점검·조치 기록 `memory-structure-audit.md`): 반영 끝난 inbox 185줄을 `inbox-archive.md`로 옮겼다(글자 그대로, 다음 반영부터 반영 끝에 옮긴다). 미반영 13줄(09:35~14:15)은 다음 정기 반영 몫. 474 스냅샷·gen1-final은 건드리지 않았다.
11. **발표(15주차 데모데이)는 12/15(화)**(12/01 종훈 님). 2세대 유지/3세대 교체, 모델 경로 결정은 이 날짜에서 거꾸로 센다. 큰 변경은 며칠 전까지 끝내고 관찰 기간을 남긴다.
12. **12/01 21시 반영**: OFFER 앞 머리말('결제서 발급을 잠시 중지했습니다.'·'조건을 확인해 주세요.') 떼기로 talk-369 wrong_item_offer가 빠지고(의도한 재분류, self_pause_missed_sale로 지정) talk-352 wrong_item_offer가 새로 잡혔다. 직전 ID 손실 0. 미결 8(다)의 talk-355 guide_without_checkout은 그대로 남았다(머리말을 떼도 겹침이 있음). 반영 끝난 21줄은 inbox-archive.md로 옮겼다. 오늘 실패 연구 밖에서 바뀐 것(키트 v5.3·메모 요약 칸·도구 목록 정리·goal v13·작업 파일 131개 보관)은 memory-structure-audit.md와 kit/README.md.

13. **12/02 09시 반영**(15줄, 09:00 전후로 붙은 08:51·09:00 두 줄 포함): 일반 규칙은 고치지 않았고 지정 사례 13건(cases_gen2.py `gen2h_cases`)을 더했다. 직전 ID 손실 0, 새 사건 45건(일반 규칙 32·지정 13). 결제 중지가 12/01 22:36 v139(정보 전용)부터 계속돼, 새 일반 규칙 사건 대부분이 no_checkout_in_text(유형 unknown) 19건과 만료 10건이다. 결제 중지 상태에서는 guide_without_checkout이 '잠시 중지' 답을 빼므로 놓친 판매는 지정 사례로만 잡힌다. 중지가 더 길어지면 '중지 중 서명 결제서 요청'을 일반 규칙으로 올릴지 정할 것. inbox의 '30분 급매 15번'은 원본상 urgent_price_update 10·urgent_card 8번이라 원본 수로 적었다. 반영 끝난 15줄은 inbox-archive.md로 옮겼다.

## 이번 세션 기록 (TK-34 → TK-36 계열, 11/28~11/30)

데모 근거 검증, 474 스냅샷 고정, 새 유형(execution·data·inverse·monitor·infra), 주인 직접 지시 대 넛지 비교, 1세대 결산·2세대 설계, gen1 최종 고정, 정기 반영 8회(1·54·34·25·7·20·31·21줄).
