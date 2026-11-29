# 키트 v5.1 → v5.2 업그레이드 매뉴얼 (아마-ZONE, 11-29)

다음 사람이 이 문서만 보고 점검·수정·복구할 수 있게 쓴 문서입니다. 명령은 모두 VPS(`ssh hostinger-vps`)에서 실행합니다.

```
D=/home/market/ai-agent-engineering-101/submissions/25620024/round-4
K=/home/market/r4kit/market-kit
```

## 1. 무엇이 바뀌나

- 바뀌는 파일은 `$K/agent_kit.py` 하나뿐입니다(수업 원본 `Q00/ai-agent-engineering-101` 커밋 `df59456`, 31줄 추가). 나머지 키트 파일(forge_runner, market_kit, maroo, miniapp, cli_model)은 v5.1과 같습니다.
- 추가되는 동작: 손님이 말을 걸 때마다 `logs/talk.jsonl`에 한 줄 쓰고, 시장 `POST /api/talk`에 알립니다. 시장 마을 화면의 ASKED·TOOLS·CONVERSATIONS 칸이 이 보고로 채워집니다.
- 보고는 별도 스레드에서 보내고 실패해도 무시합니다(`except Exception: pass`). 손님 응답을 막거나 바꾸지 않습니다.
- 응대 도구, 정책, 매입, 지갑, 본사 코드는 바뀌지 않습니다.

## 2. 재시작하면 생기는 일 (예상된 것)

| 무엇 | 바뀌나 | 영향과 대응 |
|---|---|---|
| 가게 공개 주소(cloudflare 터널) | 바뀜 | 키트가 시작할 때 시장에 다시 가입해 새 주소를 등록함. 본사 코드(lifeline, 5분 게시 타이머, 순위 집계)는 `/api/shops`에서 주소를 읽어 따라감 |
| 가게 내부 포트(35709 등) | 바뀜 | 본사 코드는 이 포트를 쓰지 않음. 수동 점검 때는 `ss -ltnp`에서 agent-card가 200인 포트를 찾음 |
| 미니앱 주소(터널) | 바뀜 | 접속 코드(`.kit/app.key`)는 그대로. 새 주소 + 예전과 같은 접속 코드로 들어감 |
| 미니앱 내부 포트 8800 | 그대로 | 본사 알림(supply_bell, 게시 알림)은 8800으로 보냄 |
| 점장 모델 9001·9002 | 그대로 | 별도 프로세스라 재시작 대상 아님 |
| 진행 중이던 손님 대화 | 끊김 | 대화 기록은 메모리에 있어 사라짐. 손님은 새 대화로 다시 옴 |
| 견적 예약(5분) | 유지 | `data/book.jsonl`에 있음 |
| 지점장(모델)의 대화 맥락 | 처음부터 | `notes.md`, 지침서, 규칙은 파일이라 그대로 읽음 |
| 가게 멈춤 | 1~3분 | 터널이 답할 때까지 기다린 뒤 가입 |

## 3. 사전 점검 (업그레이드 전에 모두 통과해야 함)

1. 새 파일이 문법상 맞는지: `/home/market/ai-agent-engineering-101/.venv/bin/python -m py_compile /tmp/agent_kit_v52.py`
2. v5.1 원본과 VPS 파일이 같은지(손댄 곳이 없는지): 수업 원본 `df59456^`의 agent_kit.py와 `diff` → 차이 없음이어야 함
3. 새로 쓰는 변수·모듈이 그 자리에 있는지: `why`, `h`, `claim`, `text`, `answer`(agent_app 안), `threading`, `urllib.request`(맨 위 import), `toolbox.ctx`
4. 재시작 때 키트가 모든 도구를 다시 읽는지: 키트는 `tools/<이름>/forge.json`의 sha256이 파일과 맞아야 도구를 읽음. 아래 점검에서 "would not load: 0"이어야 함
   ```
   cd $D && sudo -u market python3 hq/kit_preflight.py
   ```
5. 손님 응대 도구(`handles: [a2a]`)가 shopagent 하나뿐인지(같은 점검이 출력)
6. 골든 시험 전부 통과: `sudo -u market python3 hq/golden.py --dir $D`
7. 안전 모드가 아닌지: `ls $D/hq/safe_mode.json`이 없어야 함
8. 도매 창 바로 앞이 아닌지: 창은 매시 :02, :22, :42 무렵. 창이 열린 직후(예: :44~:55)에 재시작

## 4. 업그레이드 절차

```
sudo cp $K/agent_kit.py $K/agent_kit.py.v51          # 복구용 사본
sudo install -o market -g market -m 644 /tmp/agent_kit_v52.py $K/agent_kit.py
sudo systemctl restart amazone
sudo journalctl -u amazone -f | sed 's/?k=[^ ]*/?k=***/'   # 접속 코드는 화면에 남기지 않음
```

기다릴 줄: `[kit] agent_kit v5.2`, `[tunnel] https://… waiting until it answers`, `[market] shop joined as 아마-ZONE at https://…`, `[forge] loaded 36 tools`, `[app] open https://…`.

## 5. 사후 점검 (업그레이드 직후)

| 점검 | 방법 | 정상 |
|---|---|---|
| 키트 버전 | journal의 `[kit] agent_kit v5.2` | 보임 |
| 시장 등록 | `/api/shops`에서 아마-ZONE의 url | 새 터널 주소 |
| 카드 | 새 주소 + `/.well-known/agent-card.json` | 200, 설명·스킬 6개 |
| 도구 | journal `[forge] loaded N tools` | 36 (cand_ 폴더 정리 후 35~36) |
| 실제 응대 | `probe_shop.py`를 **새 공개 주소**로 실행 | 견적과 checkout_jwt, 가게 지갑 서명 True |
| 대화 보고 | `$D/logs/talk.jsonl`에 줄이 생기고, `/api/talks`에 `"to": "아마-ZONE"` | 보임 |
| 감시기 | `hq/lifeline.py --dir $D` 실행 | unreachable 없음, 안전 모드 없음 |
| 게시 | 다음 5분 안에 `hq/post_timer.log`에 posted | 보임 |
| 미니앱 | journal `[app] open` 주소의 호스트 | 새 호스트(접속 코드는 그대로) |

## 6. 문제가 생기면

| 증상 | 원인 후보 | 할 일 |
|---|---|---|
| journal에 `Traceback`이 반복되고 가게가 안 뜸 | 새 파일 오류 | 7절 복구 |
| `[forge] … not loaded` 줄 | 도구 지문 불일치 | 그 도구를 `hq/install_tool.py`로 다시 설치하거나 7절 복구 |
| 가입은 됐는데 손님 응답이 "잠시 바빠서…"만 나옴 | shopagent가 실패해 지점장에게 넘어감 | `hq/golden.py` 실행, lifeline이 직전 정상본으로 되돌리는지 확인 |
| 시장에 예전 주소가 남음 | 재가입 실패 | `sudo systemctl restart amazone` 한 번 더. 그래도 안 되면 7절 |
| talk.jsonl은 쌓이는데 `/api/talks`에 안 보임 | 시장 쪽 수신 문제 | 응대에는 영향 없음. 그대로 두고 보고만 |
| 미니앱이 안 열림 | 새 터널 주소로 안 들어감 | journal `[app] open` 줄의 새 호스트로 접속(코드는 예전 것) |

## 7. 복구 (v5.1로 되돌리기)

```
sudo install -o market -g market -m 644 $K/agent_kit.py.v51 $K/agent_kit.py
sudo systemctl restart amazone
```

복구도 재시작이라 주소가 한 번 더 바뀝니다. 복구 뒤에도 5절 점검을 그대로 합니다. 응대 도구 문제는 키트와 별개로 `hq/lkg/`(직전 정상본)와 lifeline이 되돌립니다.

## 8. 실행 결과 (11-29)

- 10:44 도매 창 매입이 끝난 뒤 10:46:25에 재시작. 11초 만에 시장 재가입, 18초 만에 미니앱까지 올라옴.
- 사전 점검 8개 통과(새 파일 문법, v5.1 원본과 동일, 새 변수·모듈, 도구 35개 전부 로드 가능, a2a는 shopagent만, 골든 60/60, 안전 모드 없음, 창 직후).
- 남아 있던 후보 폴더 `tools/cand_clerkprompt`는 키트가 도구로 읽지 않게 `tools/.deprecated`로 옮김.
- 사후 점검: 시장에 새 주소 등록, 새 주소에서 카드·스킬 6개, 공개 주소로 실제 응대(취나물 견적, 김치 결제서 서명 True), `logs/talk.jsonl` 기록과 `/api/talks`에 `to: 아마-ZONE` 확인, lifeline 정상, 골든 60/60, journal 오류 0.
- 주의: 이제 수동 점검(probe_shop.py)도 시장 대화 기록에 잡힙니다(`from: 운영자-점검` 또는 `test`). 꼭 필요할 때만 씁니다.
- 복구용 사본: `$K/agent_kit.py.v51`.

## 9. 기록

- 실행 시각, 새 주소(호스트만), 점검 결과는 `hq/changes.jsonl`(event human)과 `hq/apply_log.jsonl`에 남깁니다.
- 접속 코드, 토큰, 키는 어디에도 적지 않습니다.
