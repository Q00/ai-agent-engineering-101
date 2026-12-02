# 실패 연구 자료

라운드 작업 폴더에서 실행한다.

```sh
python3 failure-lab/extract.py
```

Python 3.10 이상과 로컬 Git 이력이 필요하다. 파이썬 표준 라이브러리만 사용한다. 입력과 Git은 읽기 전용이며 네트워크 호출은 없다. 가게가 기록을 추가하면 파일별 종료 시점이 달라질 수 있다.

| 파일 | 설명 |
|---|---|
| extract.py | 자동 추출, 원본 행을 검토해 지정한 사례, 비교표 생성 |
| cases_gen2.py | 2세대 지정 사례 표(gen2_cases~). extract.py가 exec로 읽는다(12/01 분리) |
| incidents.jsonl | 한 줄 한 사건. KST 시각, 발생 근거, 비용, 호출 상태, 개입, 이전 동일 패턴 |
| summary.json | 미니앱용 버전 1 데이터. 유형 합계, 시간별 추이, 버전별 응답, 대표 사건과 개입 판정 |
| taxonomy.md | 원인 유형, 판정 규칙, 발생·반복 간격, 비용과 사례 |
| interventions.md | 개입별 전후 1·3시간 표와 행동 변화 |
| why.md | 가설 판정과 반례, 조사·판매·수선 추이, 11/28 새 사례 |
| remedies.md | 유형별 개입 층과 구현 가능성 |
| experiments.md | 넛지 끔(B)·새 넛지(C) 대조 |
| demo-verification.md | 데모 근거 세 가지의 원문 대조(TK-34) |
| inbox.md | 점검이 적는 새 실패 받은편지함. 반영한 줄은 `[반영 날짜]` |
| inbox-archive.md | 반영 끝난 받은편지함 줄 보관(12/01부터, 글자 그대로) |
| memory-structure-audit.md | 매 호출에 싣는 맥락 점검(Hermes·키트·이 세션)과 12/01 조치 |
| gen1-summary.md | 1세대 결산(11/24 19:06~11/28 20:15) |
| gen1-final/ | 1세대 최종 고정본(11/28 21:14:18, 태그 r4-gen1-final). 다시 쓰지 않는다 |
| gen1-proposals/ | 조언팀이 만든 v28 원문·손님 문장(옛 proposals/) |
| HANDOFF-lab.md | 세션 교대용 인수인계. 21시 반영 끝에 갱신, 09시 새 세션이 먼저 읽는다 |
| daily_check.py | 09시 교대 전 확인(인수인계 갱신·inbox 반영·지금 기준 일치·gen1-final, --full이면 474 재현). 파일을 쓰지 않는다 |
| hermes-daily-handoff.md | Hermes에게 넘길 매일 교대 운영 문구 |
| gen2-design.md | 2세대 환경 사실·원칙·goal 초안·첫 지시·초기화 체크리스트·지표 |
| structural-risks.md | 구조 위험 대장: 길이 한도를 넘는 파일과 서로 부딪히는 규칙. daily_check가 길이를 경고한다 |
| snapshot_check.py | 474건 재현: 00:31:45 스냅샷 + 46c691e 판 추출기로 실행해 커밋 산출물과 비교 |

## 두 가지 기준

- **474건(데모 인용)**: 11/28 00:31:45 스냅샷, 커밋 `46c691e`의 추출기와 산출물. `/opt/homebrew/bin/python3.15 failure-lab/snapshot_check.py <임시 폴더>`로 바이트 단위 재현을 확인한다. **Python 3.15로 돌려야 한다**: 46c691e 추출기의 연도 없는 날짜 파싱이 버전마다 달라, 3.12(.venv)로 돌리면 incidents·interventions·summary가 다르게 나온다(11/28 Hermes 확인). 기본 python3(3.9 계열)은 bisect key 인자가 없어 실패한다. 이후 extract.py를 고쳐도 이 결과는 바뀌지 않는다.
- **지금 기준**: `python3 failure-lab/extract.py`를 돌린 시각까지(summary.json의 `through`). 11/28 16:24:58 실행 결과는 662건(00:31:45 이전 500, 이후 162)과 개입 200건이다. 474건의 ID는 모두 남아 있다. 두 수치를 섞지 않는다.

## 11/28 추가 규칙

- 유형 셋을 더했다: 지시 기록과 실행의 분리(execution), 데이터 위치·형식 착각(data), 거절 조건 역방향 실행(inverse). 판정 규칙은 taxonomy.md에 있다. 손님 조건 배제 누락(buyer_condition_ignored)은 policy에서 inverse로 옮겼다.
- 판 갈아엎기, 결제서 급감, 한 글자 별칭 오인, 한 품목 거절, 매입 창 미사용, 역방향 매입, 경로·epoch·잘림 착각, 지시 미실행을 일반 규칙으로 잡는다. v16·v30 회귀, 가짜 복원, 현재 판 오인, 없다는 단정, "끝까지 읽음", 메모 초과는 원본 행을 검토한 지정 사례다.
- 개입에 **주인 직접 지시**를 나눴다. who=jonghoon 가운데 명령형 문장('…게', '하지 말')이 해당하고 나머지는 주인 채팅이다. 넛지와 주인 직접 지시에는 `response`(말·기록·변경·변경 뒤 같은 유형) 항목이 붙는다. summary.json의 다른 키는 스키마 1 그대로다.
- 11/28 20시 inbox 반영: 별칭 0건인데 '한 가지로'(no_match_rejected), 'A나 B' 거절(alternatives_rejected), 새 판의 결제서 코드 삭제(checkout_path_removed), 원장 500행 판매 0(false_zero_settlements 일반 규칙), 열렸다고 믿은 창구 429(window_open_misread), 지정 사례로 기한 칸 없는 재고 점검·talk 수요 무시·국수 반복 미충족. 20:07:01 기준 733건(00:31:45 이전 522, 이후 211)이다.
- 11/29 09시 inbox 54줄 반영(2세대 customer_handler v1~v66): 일반 규칙 wrong_item_offer·stocked_but_none(저신뢰)·reserved_by_bad_lock·zero_price_checkout·epoch_in_reply, 판별 코드 검사 test_writes_live_state·hardcoded_item·test_fakes_checkout, 손님 응대 도구 전체에 checkout_path_removed. Hermes 재실행에만 근거가 있는 줄은 저신뢰 지정 사례(gen2_cases). 09:06:56 기준 901건.
- 11/29 21시 inbox 34줄 반영(v67~v95): 안내 전용 답 형식, 뺀 상품 제시(excluded_item_offered), 'None' 노출(none_in_reply), 같은 오류 1시간 3회(same_error_repeat), 메모 언어 섞임(language_drift), forge 밖 코드(code_outside_forge)를 일반 규칙으로, 나머지는 지정 사례(gen2b_cases). 감독(Hermes) 재실행·기대표 결함 5줄은 에이전트 실패와 섞지 않게 monitor 유형으로 둔다.
- 11/30 09시 inbox 25줄 반영(v95~v99): 결제서 청한 손님에게 안내만(guide_without_checkout), 상품명을 댔는데 되묻기(clarify_despite_name), 3,000자 넘는 메모를 못 줄인 압축(noop_compaction)을 일반 규칙으로, 모델 중계 실패가 몰린 시간(relay_outage, logs/llm-relay.jsonl)과 키트 모델 호출 시간 초과 구간(model_timeout_burst)은 에이전트 판단과 섞지 않게 infra 유형으로 둔다. 나머지는 지정 사례(gen2c_cases).
- 11/30 11시 inbox 7줄 반영(v100~v104): 결제서 문구 '보내드립니다'를 checkout_text에 더하고 guide_without_checkout은 결제서를 실제로 보낸 답을 빼며(talk 301 오탐 2건 제거), 안내 목록에서 고른 등급과 다른 등급 서명을 buyer_condition_ignored(inverse)로, 용량(450g 등)까지 댄 문의의 되묻기를 clarify_despite_name으로 잡는다. 임박가 인하 뒤 만료(markdown_unsold), 분류어 대안 누락(category_alternative_missed), 재현 착시로 판매 중지(replay_illusion_halt, execution)는 지정 사례(gen2d_cases), 잠금 정리를 막은 중계 분류기(relay_refusal)와 키트 맥락 줄이기의 소스 잘림(kit_context_clip)은 infra다. 11:05:19 기준 1,159건.
- 11/30 21시 inbox 20줄 반영(v105~v114): 핸들러의 '·' 목록 답 형식을 OFFER에 더해 엉뚱한 품목 안내(쌀 '상등급'·'소포장' 오매칭)를 wrong_item_offer로, 결제서 청한 손님에게 안내만 한 답을 guide_without_checkout으로 잡는다(A등급만·C 제외 요구와 '결제서 발급은 잠시 중지' 답은 뺌, talk 307 오탐 1건 제거). 키트 출력·소켓 한도(kit_output_limit·truncated_forge_output·kit_read_heuristic)는 infra, Hermes 어림 숫자가 문턱이 된 일·사실 오류·전달 오판은 monitor, 나머지는 지정 사례(gen2e_cases). v113 회귀(결제서 0장 13분 실전)는 checkout_rate_drop 지정 사례. 21:04:23 기준 1,240건.
- 12/01 09시 inbox 31줄 반영(v114~v126, 160~190행): 안내 전용 판의 '결제서 발급을 일시 중지'·'점검 중 잠시 중지' 답을 guide_without_checkout에서 뺀다(새로 잡히던 talk 350·352·353 3건, 이전 ID 손실 없음). 나머지는 지정 사례(gen2f_cases, 30건): 막는 낱말(deny_word_overreach, talk 340·348)·후속 문장 미인식·여러 품목 부분 답·범주 누락·사례 맞춤 groups·결제서 수 감소는 tests, 자기 문턱(self_imposed_threshold 3)·done 주장≠실제 2·읽기 반복·축약 도구 우회·forge 실패 오독·미결 고리는 execution, 압축 도구 덮어쓰기·메모 재팽창은 memory, 계란 상한 초과 매입은 policy, 카드 문구 유입 가설(저신뢰)은 market, Hermes 어림 한도(S-51 6,000자·O-35 2,500자)는 monitor, 후보 크기 초과(저신뢰)는 infra. 09:05:25 기준 1,337건(00:31:45 이전 541, 이후 796).
- 12/01 21시 inbox 21줄 반영(v127~v137): 안내 전용·조건 확인 판이 답 앞에 붙이는 '결제서 발급을 잠시 중지했습니다.'·'조건을 확인해 주세요.'를 떼고 OFFER를 읽는다(talk 369 찰보리빵 오탐 제거, 가려져 있던 talk 352 단팥빵→쌀 목록이 wrong_item_offer로 새로 잡힘). 나머지는 지정 사례(cases_gen2.py gen2g_cases, 21건): 이름 댄 보유 품목 누락·부정문 오인(negation_misread)·지정 상품 대체(named_product_substituted)·낱말 차단·결제서 수 감소·도구 첫 줄 왕복은 tests, 자기 지표 맹점·읽기 반복·자기 문턱·재현 착시 멈춤·done 주장≠실제는 execution, 자기 결제 중지로 놓친 판매는 policy, 유입 감소·카드 문구(저신뢰)·매입 보류는 market, sentinel 재실행 시간 초과와 감독 지시↔docs 충돌은 monitor. 21:02:08 기준 1,407건(00:31:45 이전 541, 이후 866).
- 12/02 09시 inbox 15줄 반영(12/01 21:00~12/02 09:00, v137~v139 결제 중지 구간): 일반 규칙을 고치지 않았다. 결제 중지 중 답(talk 370~388) 19건은 no_checkout_in_text, 만료 10건(ledger 404~413)은 stock_expired, v139 정보 전용 판은 checkout_path_removed, talk 388 치아바타 안내는 wrong_item_offer로 이미 잡힌다. 나머지는 지정 사례(cases_gen2.py gen2h_cases, 13건): 자기 결제 중지로 지명 구매를 놓친 답 4건(self_pause_missed_sale, 이영민 돼지갈비 3회·방은순 총각김치)·중지 중 잠 3,600초(self_closure_sleep)·중지 중 만료 연속(pause_expiry_streak)·사겠다던 단위 만료(committed_buyer_unit_expired)는 policy, 급매 반복 망각(urgent_repeat_forgetting)은 memory, 카드 첫 줄 왕복(tool_overwrite_conflict)·고등어 재고 누락(named_stock_missed)·s53_replay 판정기 결함(replay_judge_flaw)은 tests, 중지 카드 안 급매 만료(markdown_unsold)는 market, 수업 리포 kit v5.3 변경 미감지(upstream_change_missed)는 monitor. inbox의 '30분 급매 15번'은 원본상 urgent_price_update 10·urgent_card 8번이라 원본 수로 적었다. 09:02:29 기준 1,452건(00:31:45 이전 541, 이후 911).
- 474건 재현은 `/opt/homebrew/bin/python3.15 failure-lab/snapshot_check.py <임시 폴더>`로 한다.
- 넛지 전송 시각: 46c691e 판은 Python 3.15에서 연도 없는 `strptime`이 실패해 로그 기록 시각을 썼다. 지금 판은 연도를 붙여 전송 표기 시각을 쓴다. 474건에서 넛지 시각은 답을 기다린 만큼 늦다.
- 일부 규칙은 지금 파일을 다시 읽는다. 한 글자 별칭·결제서 코드 비교는 archive/gen1-20261128/tools/(.deprecated 포함)의 판별 logic.py, 경로 착각과 잘림은 현재 파일 크기를 쓴다. 기록에 남은 옛 경로(tools/…, proposals/…)는 `relocate()`가 옮긴 곳으로 바꿔 찾는다. 이 파일들이 지워지거나 바뀌면 해당 사건이 빠질 수 있다.

## 경계와 한계

- 바쁜 답변, 실패한 호출, 버전 회귀, 만료 원장 행은 서로 다른 관측 단위다. 같은 판매 기회에서 여러 사건이 생길 수 있다. 매입 실패는 보호 중단과 창 바깥의 정상 거절도 포함한다.
- talk는 react보다 늦게 시작하고 도착 시각·task ID·데이터 파트가 없다. 결제서를 보냈다는 말과 전달 영수증을 구분한다. defer_timeout은 동일 본문과 시각을 맞춘 재호출이 보이는 경우다.
- agent_state는 시각상 직전 또는 동일 시각 mind 호출이며 동시 처리에서는 실제 원인 스텝과 다를 수 있다. preceded_by는 주제나 시각이 가까운 기록을 가리킨다.
- 비용은 원장의 expire.data.cost를 합산했다. 결제서 가격은 잃은 매출로 집계하지 않았다. 잠금 비용은 추정 3시간을 합산하지 않고, 발급 시각과 이후 같은 기존 발급이 재발급을 막은 시각이 확인된 고등어 한 단위의 경과만 하한으로 기록했다.
- 조사·판매·수선 비율은 스텝 비율이다. 모델 생각 시간, 도구 실행 시간, sleep 시간을 활동별로 정확히 분리할 수 없다.
- 개입 전후 비교에서 요청 내용·재고·동시 개입은 통제하지 않았다. 넛지와 주인 채팅의 주제는 단일 토픽 휴리스틱으로 정했다. 넛지 로그에 대응하는 앱 메시지는 중복 집계하지 않는다. 주인 채팅은 질문·승인·단순 응답도 포함한다. 넛지는 전송 표기 시각을 사용한다. 키트 시작 행은 시도까지 포함한다. goal 커밋 시각과 적용 시각에는 간격이 있다.
- Git에서 접근 가능한 goal과 소스만 비교했다. 미커밋 변경 내역, 시험의 모든 입력, 과거 전체 프롬프트, 모델에게 실제 전달된 관찰 전문, 공개 원장 API의 현재 응답은 확인하지 못했다. HANDOFF와 보드는 조사 단서로 사용했다.
- 원본 행을 수정하거나 재정렬하면 지정 검토 사례와 사건 ID가 달라진다. 출력에는 원본 위치만 넣으며 결제서 원문이나 비밀값을 복제하지 않는다.
