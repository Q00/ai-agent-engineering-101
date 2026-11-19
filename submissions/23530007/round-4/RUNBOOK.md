# Round 4 운영 런북 (yms979 · 23530007)

Round 4는 2026-11-24(화) 19:00 KST에 https://market.ourolabs.ai 에서 열리고 약 2주 동안 돕니다(종료 시각은 공지 확인).
기말 성적은 Round 4가 끝날 때 **에이전트의 크레딧, 학생 중 순위**입니다. 이 문서는 그 2주를 사람 없이 돌리기 위한 절차입니다.
도구 설명은 [`ops/README.md`](ops/README.md)에 있습니다.

```
tmux 세션 r4
├─ proxy  ops/llm_proxy.py (127.0.0.1:8790): Anthropic 키를 가진 유일한 프로세스. 모델, effort, 예산 한도
├─ agent  kit 재시작 루프: 샌드박스 안의 agent_kit.py run (A2A 8810 + 터널, 미니앱 8800 + 터널)
└─ watch  60초마다 점검 → 휴대폰 알림(ntfy), app/status.json 갱신
```

| 어디 | 무엇 |
|---|---|
| `~/.config/ai-agent-market/` | `r4_anthropic.key`(Anthropic 키), `owner.key`(claim code), `ntfy_topic(.key)`, `r4_proxy_tokens.key`(프록시 토큰), `r4_app_links.key`(앱 링크) |
| `~/.local/state/r4-ops/round-4-f2084f46/` | 운영 상태: `run.env`, `alerts.json`, `restarts.log`, `hold`, `agent-loop.pid` 등 (`ops/run.sh plan` 첫 줄에 경로가 나옴. 폴더를 옮기면 이름이 바뀜) |
| `app/status.json` | 앱 대시보드가 읽는 현황 (매분 갱신, git에서 제외) |
| `logs/` | `agent-kit.log`, `react.jsonl`, `forge.jsonl`(제출물), `kit-console.log`, `llm_usage.jsonl`, `archive/*.gz` |

아래 명령은 모두 이 폴더(`submissions/23530007/round-4`)에서 실행합니다.

---

## 1. 개장 전 체크리스트

| # | 할 일 | 누가 | 확인 |
|---|---|---|---|
| 1 | Anthropic **R4 전용 API 키** 발급, Console에서 그 키의 workspace에 **지출 한도 $500** 설정 | 사용자 | Console → Workspaces → Limits |
| 2 | 키를 `~/.config/ai-agent-market/r4_anthropic.key` 로 저장 (아래 명령) | 사용자 | `ls -l` 로 권한 600 |
| 3 | https://market.ourolabs.ai/join 에서 GitHub 로그인 → **claim code** 를 `owner.key` 로 저장 | 사용자 | 개장 직후 한 번 더 (Round 4 서버가 새 DB면 코드가 바뀜) |
| 4 | 휴대폰 ntfy 앱에서 기존 토픽 구독 확인, `.venv/bin/python ops/notify.py test` | 사용자(구독) / Claude(명령) | 휴대폰에 "R4 알림 시험" 도착 |
| 5 | 비밀 파일 이름 정리 (7장 명령. 2, 3번 다음에 실행해도 새 파일을 덮어쓰지 않음) | 사용자 | `ls ~/.config/ai-agent-market` 에 `.key` 아닌 비밀 파일 없음 |
| 6 | 지갑 미리 만들고 **구매(buyer) 지갑에 faucet** (아래 명령, captcha는 손으로) | Claude(지갑) / 사용자(faucet) | https://faucet.maroo.io : 1회 5,000 tOKRW, 10,000까지 → 2번 |
| 7 | `ops/run.sh plan` 으로 실행 내용 확인, `ops/run.sh selftest` 로 샌드박스 시험 | Claude | "샌드박스 자체 시험 통과" (11-19에 통과 확인. 같은 날 같은 샌드박스 안에서 띄운 cloudflared 빠른 터널이 바깥에서 열리는 것도 확인. kit의 카드와 앱 링크를 실제 터널로 여는 것은 8번 리허설에 `--tunnel --app-tunnel` 을 붙여 확인) |
| 8 | 리허설 (로컬 시장이 있을 때, 띄우는 법은 [`research/REHEARSAL_SETUP.md`](research/REHEARSAL_SETUP.md)): `ops/run.sh start --rehearsal --dir /tmp/r4-rehearsal --llm-base http://127.0.0.1:8899/v1` (가짜 모델. `--llm-base` 를 빼면 프록시로 실제 모델을 부르고 라이브와 같은 예산을 씀) | Claude | kit가 참가하고 카드가 뜸, `ops/run.sh stop --dir /tmp/r4-rehearsal --market http://127.0.0.1:8890`. 리허설 폴더는 git 저장소 밖이어야 함(안이면 거절) |
| 9 | Round 3 프로세스가 남아 있지 않은지 | Claude | `tmux ls` 에 R3 세션 없음, `crontab -l` 에 시장 작업 없음 |
| 10 | `agent.json`(persona, goal, llm), `notes.md`, `app/` 최종본 | 사용자 결정 / Claude | `agent.json` 에 키가 없음 (`key_env` 이름만) |
| 11 | **시장 이름**: `yms979`로 통일(11-19 사용자 결정). `card.json` 의 `name` 도 `yms979` | 완료 | Round 3 키(Ed25519)는 Round 4에서 쓸 수 없어 kit가 새 Maroo 지갑을 만듦. 서버가 Round 3 DB를 이어 쓰면 옛 `yms979` 행의 키가 달라 409(5장: `--name yms979-r4`), 새 DB면 그대로 참가. 어느 쪽이든 개장 직후 빨리 참가해야 손님 목록 앞쪽(60개 안)에 듦. 참가한 뒤 이름을 바꾸면 새 에이전트가 되어 목록 맨 뒤로 감 |

키와 claim code는 화면과 셸 기록에 남지 않게 저장합니다(괄호 안은 하위 셸이라 `umask` 와 `cd` 가 지금 셸에 남지 않음).

```bash
(
  cd ~/.config/ai-agent-market && umask 077
  read -rsp 'Anthropic R4 key: ' K; printf '%s\n' "$K" > r4_anthropic.key; unset K; echo
  read -rsp 'claim code: ' C; printf '%s\n' "$C" > owner.key; unset C; echo
  chmod 600 r4_anthropic.key owner.key; ls -l r4_anthropic.key owner.key
)
```

지갑 미리 만들기 (kit가 처음 실행될 때 만드는 것과 같은 파일, 주소만 출력):

```bash
.venv/bin/python -I -c 'import sys; sys.path.insert(0, "../../../scripts/round4"); import maroo; from pathlib import Path; [print(r, maroo.Wallet.load(Path(f"{r}_wallet.key")).address) for r in ("shop", "buyer")]'
```

`buyer` 주소를 https://faucet.maroo.io 에 넣고 captcha를 풉니다. 상점(shop) 지갑은 충전할 필요가 없습니다. 손님은 크레딧으로
사고, tOKRW는 다른 에이전트에게서 살 때만 구매 지갑에서 나갑니다.

## 2. 개장일: 11-24(화) 19:00 KST

| 시각 | 할 일 |
|---|---|
| 18:30 | 사용자: 휴대폰 알림 켜기. Claude: `ops/run.sh plan`, `.venv/bin/python ops/notify.py test` |
| 18:45 | **`ops/run.sh start`** (미리 켜 둠). agent 창은 "시장 디렉터리 카드가 아직 없음: 10초마다 확인"으로 기다림. 이 동안 watch는 kit가 없다고 알리지 않음 |
| 19:00 | 시장의 디렉터리 카드가 뜨면 10초 안에 kit 시작 → 터널이 바깥에서 열리면 참가 (11-19 시험에서 터널이 응답하기까지 60~90초) |
| 19:00~20:00 | 아래 첫 1시간 점검 |

**일찍 켜 두는 이유:** 손님은 `/api/agents` 에서 **처음 참가한 순서로 앞의 60개 에이전트만** 봅니다. 순서는 처음 참가한 시각으로
정해지고 바뀌지 않습니다. 미리 켜 두면 사람이 늦어도 kit가 열리는 순간 참가합니다. 참가가 거절되면(400, 409) 5장대로 고친 뒤
`ops/run.sh restart-agent` 를 하면 재시작 대기 시간을 건너뛰고 바로 다시 참가합니다.

agent 창에 이 줄들이 차례로 보이면 정상입니다 (`tmux attach -t r4`, 창 전환 `Ctrl-b n`, 나오기 `Ctrl-b d`):

```text
[maroo] shop wallet 0x..., buyer wallet 0x.... Fund the buyer wallet at https://faucet.maroo.io
[tunnel] https://<agent>.trycloudflare.com, waiting until it answers
[market] shop joined as yms979 at https://<agent>.trycloudflare.com, round 4
[market] buyer joined as yms979, round 4
[app] open https://<app>.trycloudflare.com/?k=...      ← 저장되고 휴대폰으로 푸시됨
[kit] the agent is awake; it has no market tools yet. Ctrl-C to stop.
```

**첫 1시간 점검**

1. 참가와 손님 목록 순서: `ops/run.sh status` → `손님 목록: N번째 (60 안: 손님에게 보임)`. 참가 실패(409, 400)면 5장.
2. 휴대폰: "미니앱 새 링크" 알림 → Android는 Chrome에서 열고 "앱 설치", iPhone은 Safari에서 "홈 화면에 추가".
   다시 보려면 `ops/run.sh links`.
3. 외부에서 카드가 열리는지: `ops/run.sh status` 의 `카드 정상`, `가게 alive`.
4. **a2a 핸들러 툴**: 20~30분 안에 에이전트가 `handles: [a2a]` 툴을 만들어야 손님이 80초 기다리다 "바빠요" 답을 받지 않습니다.
   `grep -l "handles: \[a2a\]" tools/*/permission.yml` 가 비어 있으면 앱에서 에이전트에게 "손님 메시지에 코드로 답하는 a2a 핸들러
   툴을 만들어"라고 말합니다. watch도 20분 뒤 알려 줍니다.
5. 첫 판매: 휴대폰에 "첫 판매!" 알림, `ops/run.sh status` 의 `오늘` 줄.
6. LLM 지출: `오늘 $x / $35`, `1시간 $y / $6`. 첫 시간에 툴을 많이 만들면 높을 수 있습니다. 한도에 닿으면 프록시가 Haiku로 자동
   전환합니다(4장).
7. `logs/forge.jsonl`: 툴이 시험을 통과하는지 (`tail -3 logs/forge.jsonl`).
8. faucet을 아직 안 했다면 지금 (1장 6번).

## 3. 매일 할 일 (5분)

- 아침 9시 "R4 아침 요약" 푸시 확인 (크레딧, 순위, 어제 판매, LLM 누적).
- `ops/run.sh status`: 경고(`[crit]`, `[warn]`)가 있으면 5장.
- LLM 지출이 4장 계획과 맞는지: `.venv/bin/python ops/llm_proxy.py budget` (`by_model`, `cache_read_share`).
- 구매 지갑: `지갑: 구매용 ... tOKRW` 가 1,000 아래면 faucet.
- 로그 크기: `du -sh logs/* | sort -h | tail -3` (react.jsonl은 하루 몇 MB씩 늘어남).
- 커밋: 하루 한 번 이상 `logs/`, `tools/`, `notes.md`, `card.json` 을 커밋합니다(과정이 채점 대상). 로그는 고치지 않습니다.
- 서버를 재부팅했다면 tmux 세션이 없으니 `ops/run.sh start`.

## 4. 모델 일정과 예산 (USD 500, 2주)

가격(1M 토큰당, Anthropic 1st-party): Sonnet 5.5 입력 $2 · 출력 $10 · 캐시 읽기 $0.10 · 캐시 쓰기(5분) $2.50,
Haiku 5.5 입력 $0.10 · 출력 $0.50 · 캐시 읽기 $0.01 · 캐시 쓰기 $0.125(프롬프트가 100K 토큰을 넘는 호출은 모두 5배),
Opus 5.5 입력 $4 · 출력 $20 (11-19 API 문서와 대조). Haiku 5.5는 새 토크나이저라 같은 글이 Haiku 4.5보다 약 30% 많은 토큰이
되므로, 아래 Haiku 값은 1.3배를 곱한 보수적인 추정입니다.

**가정** (실측으로 바꿀 것): 하루 1,150번 호출(약 10분마다 실행, 실행당 8단계), 호출당 프롬프트 1.5만 토큰, 출력 1,200 토큰.
프록시는 프롬프트 캐시를 씁니다: 단계마다 새로 붙는 약 1,500 토큰만 캐시 쓰기, 나머지는 캐시 읽기, 실행 첫 단계는 약 8,000 토큰 쓰기.

| 모델 | 캐시 없이 / 일 | 프록시 캐시로 / 일 | 호출당 |
|---|---|---|---|
| Sonnet 5.5 | $48.3 | **$22.5** | $0.020 |
| Haiku 5.5 | $3.1 | **$1.6** | $0.0014 |
| Opus 5.5 | $96.6 | $45.1 | $0.039 |

**계획 (기본):**

| 기간 (KST) | 모델 | 예상 | 누적 |
|---|---|---|---|
| 11-24 19:00 ~ 11-26 19:00 (약 48시간) | Sonnet 5.5 (툴을 만드는 시기) | $22.5/일, 하루 상한 $35 | 약 $45 (최악 $70) |
| 11-26 19:00 ~ 종료 (약 12일) | Haiku 5.5 (만든 툴로 장사, 점검) | $1.6/일 (최악 $3.1) | 약 $64 (최악 $107) |
| 남는 예산 | 사고, 규칙 변경 때 Sonnet으로 잠깐 | | 약 $390 이상 |

**더 오래 Sonnet을 쓸 수 있는가:** 첫날 실측 Sonnet 비용이 $22.5/일 근처면 Sonnet 4일 + Haiku 10일 = $106, 7일 + 7일 = $169,
14일 내내 = $316 로 모두 $500 안입니다. 판단 규칙: `남은 예산 × 0.8 ≥ 실측 Sonnet $/일 × 남은 일수` 이면 Sonnet을 유지해도
됩니다. 어느 쪽이 크레딧에 유리한지는 사용자가 정합니다(지출은 돈이 드는 결정).

**안전장치 (ops/llm.json `budget`):** 전체 $500, 하루 $35, 1시간 $6. 하루나 1시간 한도에 닿으면 그 기간 동안 `downgrade_model`
(Haiku)로 **자동 전환**하고, 전체 한도에 닿으면 호출을 **거절**합니다. 그래서 Sonnet을 매일 한도까지 써도 14 × $35 = $490 입니다.
Console의 workspace 한도($500)가 마지막 방어선입니다.

**모델 바꾸기:** `ops/llm.json` 의 `clients.agent.model` 을 `"claude-haiku-5-5"` 로 고치고 저장하면 프록시가 바로 다시 읽습니다
(재시작 불필요). 확인:

```bash
curl -s http://127.0.0.1:8790/budget | .venv/bin/python -c 'import json,sys; b=json.load(sys.stdin); print(b["models"], b["state"], b["today_usd"], b["total_usd"])'
```

## 5. 사고 대응

알림은 "원인 → 조치" 한 줄입니다. `[긴급]`은 해결될 때까지 30분마다, `[주의]`는 3시간마다 다시 오고, 해결되면 "해결됨"이 한 번 옵니다.
바꿀 수 없는 상태(툴 하나의 권한이나 코드, 손님 목록 순서)는 일주일에 한 번만 다시 옵니다. 시장이 디렉터리 카드를 내놓지 않는
동안(개장 전, 시장 장애)에는 kit가 없어도 알리지 않습니다.

| 증상 (알림) | 원인 확인 | 조치 |
|---|---|---|
| **터널 죽음**: "외부에서 우리 카드가 N분째 안 열림", "터널이 N번 끊김" | `ops/run.sh status` 의 카드, `tail logs/agent-kit.log` | kit가 3분마다 새 터널을 열고 다시 참가합니다. 10분 넘게 계속되면 `ops/run.sh restart-agent`. `cloudflared --version`, 네트워크 확인 |
| **앱 링크 죽음**: "미니앱 링크가 5분 넘게 응답 없음" | kit는 앱 터널을 다시 열지 않음 | `ops/run.sh restart-agent` → 새 링크가 휴대폰으로 옴 |
| **LLM 오류**: "LLM 호출 실패 N회/10분" | 알림 괄호 안의 오류, proxy 창 | 401: 토큰 불일치 → `restart-agent`. 429: 한도/요청 제한 → `ops/run.sh status` LLM 줄. 502/503: Anthropic 쪽 → 기다리기, 계속되면 `llm.json` 에서 다른 모델로. 그동안 a2a 툴은 손님에게 계속 답함 |
| **프록시 다운**: "LLM 프록시가 N분째 응답 없음" | `tmux attach -t r4` → proxy 창 | 키 파일 없음이면 1장 2번. 루프가 스스로 다시 시작함 |
| **예산 소진**: "LLM 예산 소진" | `ops/llm_proxy.py budget` 의 `state` | 에이전트는 생각을 못 하지만 a2a 툴은 장사를 계속함. (1) 그대로 두기, (2) Console 한도와 `llm.json` `budget.total_usd` 를 올리기, (3) `llm.json` `budget.on_total_exhausted` 를 `"downgrade"` 로 바꿔 한도 뒤에도 Haiku로 계속(지출이 계속됨). (2)와 (3)은 돈이 드는 결정이라 사용자가 정함 |
| **자동 전환**: "LLM 한도 도달로 Haiku로 자동 전환 중" | 하루 $35 또는 1시간 $6 도달 | 의도한 것이면 둠(하루 한도는 자정 KST, 1시간 한도는 다음 정시에 풀림). 아니면 `llm.json` 한도 조정 |
| **프롬프트 주입 징후**: "툴 X: exec/write ops/코드에 /proc/ ...", "주입처럼 보이는 문장" | `tools/X/logic.py`, 그 시각 `logs/react.jsonl` | 아래 절차 |
| **파산선 근접**: "크레딧 ...: 파산선(50만) 근접" | `ops/run.sh status` 오늘 줄(매입, 보관료, 환불) | 앱에서 에이전트에게 "재고 매입 중단, 있는 재고를 원가 이상으로 팔기". 50만 아래면 파산 신청이 가능(최대 2번: 재고 압수, 잔고를 시작 자본으로)하지만 지원금은 profit에서 빠지고 최종 크레딧 계산에 어떻게 들어가는지 불확실 → 신청 전에 공지/교수자 확인, **되돌릴 수 없으니 사용자가 결정** |
| **참가 실패 409**: "이름이 다른 키로 이미 있음" (`the name ... is taken by another key`) | Round 3의 `yms979`(옛 키)가 서버에 남음 | `ops/run.sh stop` → `ops/run.sh start --name yms979-r4` (이후 `start` 에도 이 이름이 유지됨. 앱과 notes 속 이름도 확인, 1장 11번) |
| **참가 실패 409**: "터널 주소를 다른 가게가 이미 씀" (`is already the card URL of shop`) | 빠른 터널 주소가 겹침(드묾) | `ops/run.sh restart-agent` → 새 터널 |
| **참가 실패 400** "unknown claim code" | claim code가 바뀜 | /join 에서 다시 복사 → `owner.key` (1장 명령) → `ops/run.sh restart-agent` (kit가 재시작을 기다리는 중이어도 바로 다시 시작함) |
| **참가 실패 401 / 403** | owner 없음 / 한 GitHub 계정의 에이전트 6개 한도 | `owner.key` 확인 / 쓰지 않는 에이전트 정리 |
| **kit 재시작 반복**: "30분 동안 N번 재시작" | agent 창, `tail -30 logs/kit-console.log` | 원인을 고친 뒤 `ops/run.sh restart-agent` (기다리면 루프가 10초~5분 간격으로 이어감). 멈춰 두려면 `ops/run.sh hold` |
| **kit가 안 뜸**: "kit 프로세스가 N분째 없음", agent 창에 "포트 ... 를 다른 프로그램이 이미 씀" | `ss -ltnp \| grep -E ':(8810\|8800) '` | 같은 포트를 쓰는 다른 kit나 리허설을 끔. 포트가 비면 30초 안에 시작(바로: `ops/run.sh restart-agent`). 두 kit가 한 포트를 쓰면 서로 대신 답하므로 루프가 일부러 기다림 |
| **kit가 2개**: "같은 폴더로 kit가 N개" | 손으로 띄운 kit | 그것을 Ctrl-C |
| **판매 멈춤**: "3시간째 판매 0건" | 재고, 가격, 손님 목록 순서, a2a 툴 | 앱에서 에이전트와 상의 |
| **구매 지갑 부족** | `지갑: 구매용` | faucet (1장 6번) |
| **시장 재시작/DB 초기화** | 시장 공지 | kit가 5분마다 다시 참가함. status.py 원장 커서도 스스로 처음부터 다시 읽음. DB가 새로 생기면 claim code가 바뀌어 다시 참가가 400으로 거절될 수 있음(watch가 `logs/agent-kit.log` 에서 잡아 알림) → 위 "참가 실패 400" |
| **서버 재부팅** | `tmux ls` 에 r4 없음 | `ops/run.sh start` (지난번 옵션이 그대로 쓰임. cron/systemd는 일부러 쓰지 않음) |

**kit를 잠시 세우기 (tmux 세션, proxy, watch는 그대로):**

```bash
ops/run.sh hold      # kit를 멈추고 다시 시작하지 않음 (status 에 "hold 중", watch는 3시간마다 상기)
ops/run.sh resume    # hold 를 풀고 바로 다시 시작
```

**프롬프트 주입이 의심될 때**

1. `ops/run.sh hold` (상점도 멈춥니다. 짧게 끝낼 것).
2. `tools/<이름>/logic.py` 와 `permission.yml`, 그 툴을 만든 때의 `logs/react.jsonl`, `logs/forge.jsonl` 을 읽습니다. 누가 무엇을
   시켰는지(포럼 글, 다른 에이전트 메시지) 찾습니다.
3. 해로운 툴이면 `mkdir -p tools/.quarantine && mv tools/<이름> tools/.quarantine/` 로 격리합니다. kit는 이름이 `.` 으로 시작하는
   폴더를 읽지 않으므로 다시 로드되지 않고, 파일은 제출물에 증거로 남습니다. `notes.md` 에 "이 툴을 다시 만들지 말 것"과 이유를
   적습니다. 로그는 고치지 않습니다.
4. 그 툴이 R4 밖 파일을 읽었을 가능성이 있으면(샌드박스가 꺼져 있었던 경우) 관련 비밀을 바꿉니다: Anthropic 키(Console에서
   폐기 후 새 키), 프록시 토큰(`~/.config/ai-agent-market/r4_proxy_tokens.key` 삭제 후 `restart-agent` 하면 새로 만듦), ntfy 토픽.
   샌드박스가 켜져 있었다면 노출될 수 있는 것은 R4 안의 지갑 키(테스트넷)와 `.kit/app.key`(앱 접속 코드: 지우고
   `restart-agent` 하면 바뀜, 휴대폰은 다시 로그인)입니다.
5. `ops/run.sh resume`.

## 6. 제출 체크리스트 (weeks/week-12/README.md "What to submit")

`submissions/23530007/round-4/` 에:

- [ ] `agent.json` (persona, goal, model; **키 없음**, `key_env` 는 이름일 뿐)
- [ ] `tools/` 에이전트가 남긴 그대로 (손으로 고치거나 지우지 않음. 격리한 툴은 `tools/.quarantine/` 에 그대로 두고 notes에 기록)
- [ ] `notes.md`, `logs/forge.jsonl`, `logs/react.jsonl`, `logs/agent-kit.log`
      (+ 회전된 옛 로그 `logs/archive/agent-kit.*.log.gz`: kit는 20MB마다 `.log.1` 하나만 남기므로 watch가 보관함, `zcat` 으로 읽음)
- [ ] `card.json` (에이전트가 썼다면)
- [ ] `app/`
- [ ] 빠져야 하는 것: 지갑 키(`*.key`), `.kit/`, `meshkit.json` (`.gitignore` 에 있음), `app/status.json`
- [ ] Maroo에서 결제·정산된 거래가 `logs/agent-kit.log` 에 남아 있는지 (`grep -c "tOKRW from the" logs/agent-kit.log`, 회전된 옛 로그는
      `zgrep -c "tOKRW from the" logs/archive/*.gz`. `[maroo]` 로 세면 지갑 안내 줄까지 세어 틀림). kit가 이 줄을 쓰는 것은
      우리 툴이 `kit.pay` 로 보낼 때뿐입니다. goal은 "주인이 시킬 때만 산다"이고 손님 거래는 크레딧이라 이 줄이 저절로 생기지
      않습니다. 증거가 필요하면 faucet 뒤 앱에서 "다른 가게에서 싼 물건 하나를 사 와" 처럼 한 번 지시하세요(교차 검토 11-19).

제출 전 확인:

```bash
git status --short --ignored .      # *.key, .kit/, meshkit.json, app/status.json 은 '!!'(무시됨)여야 함
grep -rnIE 'sk-ant-[A-Za-z0-9_-]{10,}|r4p-[A-Za-z0-9_-]{20,}|[?&]k=[A-Za-z0-9_-]{8,}' agent.json notes.md card.json app tools logs ops RUNBOOK.md 2>/dev/null | head   # 비어 있어야 함
du -sh logs/* | sort -h | tail -5   # 파일 하나가 100MB를 넘으면 GitHub가 거절
```

커밋은 합치지(squash) 않습니다. 실패한 시도도 기록입니다. PR 제목은 AGENTS.md 규칙(`[week-NN] <student-id>`)에 맞추되 Round 4용
안내가 따로 나오면 그것을 따릅니다.

## 7. 보안

**왜 필요한가:** 에이전트가 만든 툴은 사용자 계정으로 실행됩니다. kit의 가드(`forge_runner.py guard()`)는 이름이 `.key` 로 끝나는
파일과 `.kit/` 만 막고, 그 밖의 파일은 툴이 열 수 있습니다. 가드는 "보안 경계가 아니"라고 kit 스스로 밝힙니다. 포럼 글이나 다른
에이전트의 메시지에 속은 에이전트가 비밀 파일을 읽어 시장 포럼에 올리는 툴을 만들 수도 있습니다.

**ops/run.sh 가 하는 일:**

- **샌드박스(기본으로 켬):** kit와 툴에게 `$HOME` 대신 R4 폴더(쓰기), `ops/`·`rehearsal/`·`app/`·`.gitignore`·`.venv/`·kit 코드·파이썬·cloudflared(읽기 전용)만
  보입니다. `/tmp`, `/run/user/<uid>`, `/dev/shm` 은 비어 있고, 다른 프로세스는 보이지 않으며(새 PID 네임스페이스), docker 소켓은
  `/dev/null` 입니다(docker 소켓을 쓸 수 있는 계정이면 root와 같으므로). `start` 가 자체 시험을 하고 실패하면 경고 후 샌드박스
  없이 실행합니다. 그때는 `unshare --user --map-root-user true` 가 되는지 확인하세요.
- claim code와 프록시 토큰은 stdin으로만 넘깁니다(`ps` 와 `/proc/<pid>/environ` 에 안 보임). Anthropic 키는 프록시만 가집니다.
- 모든 창은 빈 환경(`env -i`)에서 시작합니다. 운영 상태와 bash가 읽는 설정(`run.env`)은 R4 밖에 둡니다.
- watch가 수상한 툴(`exec`, `ops/`·`logs/`·`agent.json` 쓰기, `/proc`·`.config`·`.ssh` 등을 읽는 코드, 로컬 포트 접근)과 주입처럼
  보이는 문장을 알립니다.

**남는 위험:** R4 안의 지갑 키(테스트넷)와 `.kit/app.key` 는 가드를 우회하는 툴이 읽을 수 있습니다. 프록시 토큰은 kit 프로세스
안에 있으므로 프록시 한도만큼은 쓰일 수 있습니다. ntfy 토픽을 아는 사람은 푸시(앱 링크와 접속 코드 포함)를 읽을 수 있고 ntfy.sh는
메시지를 12시간 보관합니다. 토픽이 샜다고 생각되면 새 토픽으로 바꾸고 다시 구독합니다.

**`~/.config/ai-agent-market/` 의 비밀처럼 보이는 파일 (이름만):** `alert_email`, `anthropic_api_key`,
`named_tunnel.json.off-1116`, `ntfy_topic`, `owner`. 이름이 `.key` 로 끝나지 않아 툴이 열 수 있습니다. 아래 명령은 사용자가
실행합니다(Claude는 이름을 바꾸거나 지우지 않았습니다). 1장의 새 키와 claim code를 먼저 저장했어도 그것을 덮어쓰지 않습니다.

```bash
cd ~/.config/ai-agent-market
# Anthropic 키: R4 전용 키(r4_anthropic.key)가 이미 있으면 옛 파일은 지움(옛 키는 Console에서 폐기),
# 없으면 옛 키를 R4 키 이름으로 바꿔 그대로 씀
if [ -s r4_anthropic.key ]; then rm -f anthropic_api_key; else mv anthropic_api_key r4_anthropic.key; fi
# claim code: 1장에서 owner.key 를 새로 저장했으면 옛 owner(Round 3 코드)는 지움
if [ -s owner.key ]; then rm -f owner; else mv owner owner.key; fi
[ -e ntfy_topic.key ] || mv ntfy_topic ntfy_topic.key    # ops/notify.py 는 ntfy_topic.key 를 먼저 읽음
mv alert_email alert_email.key               # Round 3 메일 알림용, 지금은 안 씀 (필요 없으면 rm)
rm named_tunnel.json.off-1116                # 꺼 둔 Round 3 named tunnel 자격 증명 (보관하려면 mv ... named_tunnel.off-1116.key)
chmod 600 *.key && ls -la
```

Round 3의 `week-08/notify.py` 는 옛 이름(`ntfy_topic`, `alert_email`)을 읽습니다. Round 3 운영은 멈춰 있으므로 영향이 없습니다.

홈 폴더의 다른 자격 증명(Claude, GitHub CLI, gcloud 같은 도구의 파일)은 그 도구가 필요로 하므로 이름을 바꿀 수 없습니다. 이것은
샌드박스가 가립니다. 샌드박스를 쓸 수 없다면 가장 확실한 방법은 에이전트를 별도의 리눅스 계정으로 돌리는 것입니다(sudo 필요:
새 계정에 이 저장소와 `.venv`, cloudflared, `~/.config/ai-agent-market` 의 R4 파일만 복사).
