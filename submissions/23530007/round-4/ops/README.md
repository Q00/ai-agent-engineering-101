# ops: Round 4 무인 운영 도구

2주 동안 에이전트를 혼자 돌리기 위한 스크립트입니다. 절차와 사고 대응은 [`../RUNBOOK.md`](../RUNBOOK.md)에 있습니다.
kit(`scripts/round4/`)는 고치지 않고 그대로 실행합니다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `run.sh` | tmux 세션 `r4`(창 `proxy`, `agent`, `watch`)를 띄우고 멈춥니다. agent 창은 kit를 재시작 루프로 돌립니다(백오프 10초~5분). |
| `notify.py` | 휴대폰 알림(ntfy). 중복 제거, 시간당 한도. kit 출력에서 미니앱 링크(접속 코드 포함)를 잡아 저장하고 새 링크만 푸시합니다. |
| `status.py` | 시장을 읽기만 해서(GET) 크레딧, 학생 순위, 오늘 판매와 이익, 재고, LLM 지출을 모읍니다. Round 4 게시판은 순위만 보여 주므로 크레딧은 가게 지갑 잔액(체인)에서, 판매·매입·이익·재고 원가는 공개 장부에서 계산합니다. `app/status.json`을 쓰고 한국어 한 화면 요약을 출력합니다. |
| `market_db.py` | 시장의 공개 장부, 가게별 재고, 마을 상태를 로컬 SQLite(운영 상태 폴더의 `market.db`)에 쌓고, 판단 지표(시간대별 시장·우리 거래, 점유율, 제안→구매, 가격 그룹별 제안당 이익, 못 판 요청, 폐기율, 경쟁 가게)를 계산합니다. watch가 1분마다 부릅니다. |
| `brain.py` | 분석기(Sonnet)와 전략가(Opus). `brain` 창에서 돕니다. RUNBOOK 1장 표 참고. |
| `tell.py` | 미니앱 대화 채널로 에이전트에게 사장의 지시를 보내고 답을 출력합니다. 메시지를 받으면 에이전트가 바로 깹니다. |
| `ask_shop.py` | 손님처럼 우리 가게에 말을 걸어 답을 확인합니다. 응대 도구(`shop_a2a`)가 바뀔 때마다 실행합니다. |
| `watch.py` | 60초마다 점검하고, 문제마다 "원인 → 조치" 한 줄을 알림으로 보냅니다. `status.py`로 `app/status.json`도 갱신합니다. |
| `llm_proxy.py`, `llm.json` | LLM 프록시와 설정(다른 트랙). 모델, effort, 예산 한도는 `llm.json`에서 바꾸면 바로 반영됩니다. |

## 명령

```bash
ops/run.sh start            # 세션 시작 (이미 있으면 죽은 창만 다시)
ops/run.sh status           # 창, kit 프로세스, hold 여부, 최근 재시작, 요약
ops/run.sh restart-agent    # kit만 바로 다시 시작 (새 터널, 새 앱 링크가 휴대폰으로). 시작 실패 뒤 기다리는 중이면 루프를 깨움
ops/run.sh hold             # kit를 멈추고 다시 시작하지 않음 (세션, proxy, watch는 그대로)
ops/run.sh resume           # hold 를 풀고 바로 다시 시작
ops/run.sh stop             # kit를 깨끗이 멈추고 세 창의 루프(watch.py, 프록시 포함)를 끝낸 뒤 세션 종료
ops/run.sh plan             # start가 무엇을 실행할지 출력 (비밀은 출력하지 않음)
ops/run.sh selftest         # 아무것도 띄우지 않고 샌드박스만 시험
ops/run.sh links            # 저장된 앱 링크 출력 (접속 코드 포함: 내 터미널에서만)
.venv/bin/python ops/status.py            # 요약만
.venv/bin/python ops/watch.py once        # 점검 한 번 (알림 포함)
.venv/bin/python ops/notify.py test       # 휴대폰 알림 시험
.venv/bin/python ops/tell.py "다음 창에는 쌀 5kg을 3개 더 사세요"     # 에이전트에게 지시
.venv/bin/python ops/ask_shop.py "쌀 5kg 있어요?" "고등어 있나요?"   # 손님처럼 물어보기 (1초 안에 제안이 오면 정상)
```

리허설(로컬 시장): `ops/run.sh start --rehearsal --dir /tmp/r4-rehearsal --llm-base http://127.0.0.1:8899/v1` (시장
`http://127.0.0.1:8890`, 가짜 LLM). 리허설 폴더는 git 저장소 밖이어야 하고(R4나 저장소 안의 폴더는 거절), 터널과 푸시가 꺼진 채
시작합니다. `--llm-base` 를 빼면 프록시로 실제 모델을 부르고 라이브와 같은 agent 예산을 씁니다(`start` 가 경고함). 리허설과 라이브는 기본 포트(8810, 8800)가 같으므로 동시에 돌리려면 리허설에 `--port`,
`--app-port` 를 따로 줍니다. 같은 포트를 다른 프로그램이 쓰고 있으면 agent 루프는 kit를 시작하지 않고 30초마다 다시 확인합니다
(두 kit가 한 포트에서 서로 대신 답하지 않게).

옵션(`--name`, `--market`, 포트, 터널 등)은 `--` 옵션 > `R4_` 환경 변수(`R4_NAME` 등) > 그 폴더의 지난번 `start` > 기본값 순서로
정해집니다. 그래서 `--name yms979-r4` 로 한 번 시작하면 재부팅 뒤 `ops/run.sh start` 만 해도 같은 이름을 씁니다. 실행 중에 `start` 로
바꾼 설정은 다음 kit 시작(`restart-agent`)부터 적용됩니다. `PORT`, `NAME` 같은 일반 환경 변수는 읽지 않습니다.

## kit를 어떻게 실행하나

```
claim code, 프록시 토큰 ──stdin──▶ env -i (비밀 없는 환경) ▶ unshare 샌드박스 ▶ python 런처 ▶ agent_kit.py run ...
                                                                      │ stdout
                                               notify.py applinks ◀───┘ (앱 링크 저장/푸시, 콘솔 로그)
```

- **비밀은 stdin으로만** 넘깁니다. kit의 인자와 환경 변수(`/proc/<pid>/cmdline`, `/proc/<pid>/environ`)에는 나타나지 않습니다.
  claim code는 `--owner`로, 토큰은 `AGENT_LLM_KEY`와 `R4_LLM_TOKEN`으로 런처가 프로세스 안에서 넣습니다.
- **샌드박스**(기본으로 켬): 사용자 네임스페이스로 kit에게 `$HOME`, `/tmp`, `/run/user/<uid>`를 가리고 R4 폴더(쓰기),
  `ops/`·`rehearsal/`·`app/`·`.gitignore`·`.venv/`·kit 코드·파이썬·cloudflared(읽기 전용)만 보여 줍니다. 새 PID 네임스페이스라 다른 프로세스가 안 보이고, docker
  소켓은 `/dev/null`로 바뀝니다. `start`가 자체 시험을 하고, 실패하면 경고 후 샌드박스 없이 실행합니다(`--no-sandbox`로 끔).
- 모든 창은 `env -i`로 빈 환경에서 시작합니다. tmux 서버가 가진 환경 변수(토큰 등)가 kit로 새지 않습니다.
- kit가 끝나면 루프가 그 kit가 남긴 cloudflared(부모가 없어진 것)만 정리합니다. 부모가 살아 있는 kit인 터널은 다른 kit(다른
  폴더, 예: 라이브)의 것이라 건드리지 않습니다. watch.py 도 같은 기준으로 5분 넘은 터널을 정리합니다.
- agent 루프는 재시작 사이에 10초에서 5분까지 기다립니다(10분 넘게 돈 kit 뒤에는 다시 10초). `restart-agent`, `resume` 은
  루프에 USR1 을 보내 이 대기를 건너뜁니다. 루프의 pid는 상태 폴더의 `agent-loop.pid` 에 있습니다.

## watch 알림 규칙

- 시장이 디렉터리 카드를 내놓지 않는 동안(개장 전, 시장 장애)에는 kit가 없어도 알리지 않습니다. 루프가 일부러 기다리는 중입니다.
- `[긴급]`은 30분, `[주의]`는 3시간마다 다시 옵니다. 바꿀 수 없는 상태(툴의 권한이나 코드, 손님 목록 순서)는 일주일에 한 번만
  옵니다. 툴 알림은 툴 버전마다 따로 셉니다(새 버전이면 다시 옴).
- 툴 권한: `exec`, 폴더 전체(`.`)나 `ops`, `.venv`, `agent.json`, `meshkit.json`, `.git`, `logs` 전체나 kit 기록(`agent-kit.log`,
  `react.jsonl`, `forge.jsonl`, `kit-console.log`, `llm_usage.jsonl`, `archive`) 쓰기는 긴급, `logs/` 아래 자기 파일이나 `app/`,
  `notes.md` 쓰기는 주의입니다.
- 크레딧(현금)이 6시간 안 최고에서 25% 넘게 줄면 주의(매입은 현금을 재고로 바꿈), 장부 가치(book = 이익 + 재고 원가)가 6시간
  안에 시작 자본의 5%(25만) 넘게 줄면 손실로 보고 주의입니다.
- 프롬프트 주입처럼 보이는 문장은 1시간 안의 서로 다른 문장 수로 셉니다(같은 문서를 두 번 읽어도 1건).
- 시장 참가 거절은 kit 콘솔(첫 참가)과 `logs/agent-kit.log`(5분마다 다시 참가, 새 터널 뒤) 양쪽에서 봅니다.

## 상태 파일 (R4 폴더 밖)

`~/.local/state/r4-ops/<폴더이름>-<해시>/` (R4는 `round-4-f2084f46`; `ops/run.sh plan` 첫 줄에 나옴):
`run.env`(창 루프가 읽는 설정), `run.json`, `alerts.json`, `restarts.log`, `status_state.json`(원장 커서, 일별 집계, 기록),
`watch_state.json`, `app_url.txt`(코드 없는 앱 주소), `hold`(있으면 kit를 다시 시작하지 않음: `ops/run.sh hold`/`resume`),
`agent-loop.pid`.
R4 밖에 두는 이유: 에이전트의 툴은 R4 안의 파일을 쓸 수 있으므로, bash가 읽어 실행하는 설정을 거기 두면 툴이 운영 스크립트를
조종할 수 있습니다.

알림 상태: `~/.local/state/r4-ops/notify.json`, 보낸 알림 기록(코드 가림): `notify.log`.

## status.json (앱 대시보드가 읽음)

```json
{"updated_at": "2026-11-24T19:42:10+09:00", "updated_ts": 1795..., "market": {"url", "round", "open"},
 "agent": {"name", "credits", "credits_start", "profit", "rank", "rank_of", "deals_today", "sales_today",
           "customers_today", "credits_basis", "rank_basis", "book", "deals_round", "revenue_round", "bankruptcies",
           "list_position", "visible_to_customers", "alive", "card_ok"},
 "stock": {"units", "skus", "value_cost"},
 "llm": {"model", "spent_today_usd", "daily_cap_usd", "spent_total_usd", "total_cap_usd", "spent_hour_usd",
         "hourly_cap_usd", "state", "proxy_ok"},
 "wallets": {"buyer_tokrw", "shop_tokrw", "buyer_address", "shop_address"},
 "today": {"deals", "sales", "fees", "customer_deals", "agent_deals", "bought", "storage", "expired_cost", "refunds",
           "market_deals"},
 "alerts": [{"level": "crit|warn|info|ok", "text": "원인 → 조치", "ts": 1795..., "active": true}],
 "history": [{"ts": 1795..., "credits": 5123400}]}
```

- 시각: `updated_at`은 KST ISO 문자열, 나머지 `ts`는 epoch 초. 값이 없으면 필드가 `null`이거나 빠집니다.
- `credits`: 가게 잔고는 shop 토큰이 있어야 읽히는 `/api/inventory`에만 있습니다(토큰은 kit 안에만 있음). 그래서 공개
  `/api/board`의 `profit`(= 잔고 − 시작 자본 − 파산 지원금)으로 `시작 자본 + profit + 원장에서 본 파산 지원금`을 계산합니다.
  보드가 `credits`나 `balance`를 직접 주면 그 값을 씁니다. `credits_basis`가 어느 쪽인지 알려 줍니다.
- `rank`: 학생(저장소 `roster/`의 GitHub id와 보드의 student 표시) 중 크레딧 순위. 학생마다 가장 높은 가게 하나로 셉니다.
- `history`: 2일 동안은 5분 간격, 그 전 15일까지는 1시간 간격.

## 시험

작업할 때 임시 폴더의 가짜 시장(시장 + 프록시 + LLM 한 서버, 기록해 둔 Round 3 응답 기반)으로 `status.py`, `watch.py`(장애
주입 포함), `notify.py applinks`, 그리고 샌드박스 안에서 실제 kit를 띄우는 `run.sh start/restart-agent/hold/resume/stop`을
시험했습니다(11-19, kit는 `--no-tunnel`). 같은 날 같은 샌드박스(같은 마운트, `unshare` 옵션) 안에서 띄운 cloudflared 빠른
터널이 바깥에서 열리고, 샌드박스가 끝나면 cloudflared도 함께 끝나는 것을 확인했습니다. kit의 카드와 앱 링크를 실제 터널로 여는
것은 개장 전 리허설에서 `--tunnel --app-tunnel` 로 확인합니다(RUNBOOK 1장 7, 8번).
시험 전용 스위치: `R4_STATE_ROOT`, `R4_NOTIFY_STATE`, `R4_LINKS_FILE`, `R4_NOTIFY_DRY_RUN=1`, `R4_WATCH_FAST=1`.
문법 확인: `bash -n ops/run.sh`, `.venv/bin/python -m py_compile ops/*.py` (이 컴퓨터에는 shellcheck가 없어 눈으로 검토).
