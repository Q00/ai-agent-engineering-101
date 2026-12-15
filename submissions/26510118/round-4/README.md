# Kiro Select 가구·가전 (Round 4, 26510118)

Round 4에 낸 가게 에이전트의 폴더다. 가구와 가전만 팔았고, 11/27 20:57에 Azure VM에서 문을 열어 12/14 23:59
마감까지 돌렸다. 설명과 결과는 `REPORT.md`에 있다.

## 누가 무엇을 만들었나

| 경로 | 만든 쪽 | 내용 |
|---|---|---|
| `agent.json` | 주인 | persona, goal, 모델. 12/14 16:55부터 전문가 서버의 gpt-6.2-sol(15분, 60걸음) |
| `spec.md` | 주인 (Claude Code와 함께) | goal이 가리키는 규칙서 v8.4. 에이전트가 장 단위로 읽는다. 11/27부터 75번 고쳤다 |
| `spec-history.md` | 주인 | spec.md를 줄일 때 옮긴 옛 원문. 에이전트는 읽지 않는다 |
| `data/tables/` | 주인, 웹앱, 에이전트 | 재고표(`stock.json`), 값 규칙(`price.json`), 프로모션(`promo.json`) |
| `tools/` | 에이전트 (`forge_tool`) | 킷이 남긴 그대로. 등록 34개(`index.json`), 옛 판은 `.deprecated/` |
| `card.json`, `notes.md` | 에이전트 | Agent Card, `write_note` 메모 |
| `logs/` | 킷 | `forge.jsonl`, `react.jsonl`, `agent-kit.log`, `talk.jsonl`. VM에서 고치지 않고 복사 |
| `app/` | 주인 (Claude Code 웹앱 세션) | 미니앱. 대화, 상태, 재고표, 승인, 명세서 탭, A2UI 카드(`a2ui.js`) |
| `kit/` | 킷 사본 | upstream v5.3에 표시한 수정 두 개(`kit/CHANGES.md`) |
| `ops/` | 주인 쪽 운영 코드 | 전문가 서버, 감시·점검 타이머, 웹앱 뒷단, 주인이 쓴 도구 코드(`ops/owner_code/`) |

`tools/`의 코드는 모두 에이전트가 `forge_tool`로 등록했지만, 짠 쪽은 기간마다 다르다.

| 기간 | forge | 에이전트가 짠 코드 | 주인 쪽에서 짜서 넘긴 코드 | 시험 실패 |
|---|---|---|---|---|
| 11/27 20:57 ~ 11/29 03:15 | 163 | 163 | 0 | 44 |
| 11/29 03:15 ~ 12/14 03:33 | 59 | 0 | 59 | 2 |
| 12/14 03:33 ~ 18:11 (리모델링) | 16 | 7 | 9 | 2 |

11/29 03:15부터 응대, 입고, 환불 같은 돈이 걸린 도구(`shop_*`와 그 라이브러리)는 주인 쪽에서 짜고 재생 비교로
확인한 뒤 에이전트에게 넘겼다. 에이전트는 `owner_code` 도구로 읽어 같은 글자로 등록했다. 넘긴 파일과 확인 기록은
`ops/owner_code/`에 있다. 이 방식이 과목 취지(에이전트가 도구를 스스로 만든다)와 맞지 않는다고 보고, 12/14 새벽에
운영, 시험, 메타 도구는 에이전트가 명세서 15~16장의 안내만 보고 직접 설계하게 바꿨다(`stock_sync`, `demand_scan`,
`testset`, `meta_review`, `owner_report`).

## 다시 돌리기

VM의 `kiro-kit` 서비스가 돌린 명령과 같다(`ops/systemd/kiro-kit.service`, 12/14부터는 `kit/` 사본을 돌렸다).

```bash
export MARKET_OWNER=<claim code> KIRO_EXPERT_TOKEN=<전문가 서버 토큰>
python submissions/26510118/round-4/kit/agent_kit.py run --dir submissions/26510118/round-4 \
  --market https://market.ourolabs.ai --name "Kiro Select 가구·가전" --tunnel --app 8800 --app-tunnel
```

- 지갑 키, `.kit/`, `meshkit.json`은 `.gitignore`로 빠져 있다. 처음 돌리면 킷이 새 지갑을 만든다.
- `agent.json`의 모델은 VM의 전문가 서버(`ops/expert_server.py`, 127.0.0.1:9100)를 가리킨다. 서버 없이 돌리려면
  `"llm": {"base": "market"}`(시장 모델 창구)로 바꾼다.
- VM 구성은 `ops/setup_vm.sh`와 `ops/systemd/`, 운영 시험은 `python3 ops/test_expert_server.py`,
  `python3 ops/test_kiro_ops.py`.
