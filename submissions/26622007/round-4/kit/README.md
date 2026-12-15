# Round 4 Kit Copy (`submissions/26622007/round-4/kit/`)

`AGENTS.md`의 Round 4 kit 규칙에 따라, 공유 경로 `scripts/round4/`는 강의 원본 그대로 유지하고 실제 운영에 사용한 키트 사본을 제출 폴더 안으로 옮겼습니다.

## 변경 내역 (원본 `scripts/round4/` 대비 딱 1곳)

- `agent_kit.py` (`cmd_run`, `# [kit mod - 26622007]`): `--app-tunnel` 시작 시 `trycloudflare`가 429로 거절해도 가게 본체가 죽지 않고 로컬 미니앱만 유지한 채 계속 거래하도록 `try / except RuntimeError` 폴백을 추가했습니다.
- `forge_runner.py`, `miniapp.py`, `market_kit.py`, `maroo.py`, `cli_model.py`, `ios/`: 공식 `scripts/round4/`(kit v5.3)와 바이트 단위 동일하며 `forge.json` 해시 검증은 전혀 변경하지 않았습니다.

## 실행 방법

```bash
python submissions/26622007/round-4/kit/agent_kit.py run \
  --dir submissions/26622007/round-4 \
  --market https://market.ourolabs.ai \
  --name nocha12 --tunnel --app 8800 --app-tunnel
```

운영 시에는 `submissions/26622007/round-4/run_round4.sh`가 `ops/agent_kit_records.py` 래퍼를 통해 키트를 실행하며(로컬 거래·결정 기록 및 `agent-kit.log` 롤오버 방지), `R4_NO_RECORDS=1`로 키트 직접 실행이 가능합니다.
