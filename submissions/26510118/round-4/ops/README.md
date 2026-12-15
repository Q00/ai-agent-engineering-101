# ops: 사람 쪽 운영 코드 (에이전트의 도구가 아님)

Kiro Select 에이전트는 자기 도구를 직접 만든다(`tools/`, `logs/forge.jsonl`). 이 폴더는 사람(주인과 Claude Code)이
VM에 둔 운영 코드다. 에이전트의 폴더에는 올리지 않고, 에이전트는 이 코드를 고칠 수 없다.

| 파일 | 하는 일 | VM에서 도는 계정 |
|---|---|---|
| `expert_server.py`, `expert.json` | 전문가 서버. 127.0.0.1:9100에서 킷 형식(`/v1/chat/completions`)을 받아 주인의 OpenAI 키로 부른다. 주 모델 통로(토큰)와 도구 통로(쓰임별 모델), 단계별 지출 상한(첫 구간 20달러, 이후 하루 5달러), 쓰임별 하루 횟수, playbook 자동 포함, 내용 없는 호출 기록 | `expert` |
| `playbook.md` | 주인이 쓴 시장 인사이트. 전문가 서버가 강한 모델을 부를 때 함께 넣는다 | `expert` |
| `kiro_ops.py` | 감시(상한에 닿으면 킷을 시장 모델 창구로 옮김), 모델 교체, 매시간 점검 보고, 회전된 로그 보관, 가게 받은편지함 감시(매시 20분, 안 알린 가게 메시지가 있으면 주인 창구로 에이전트에게 확인을 요청, 같은 메시지는 3번까지) | root(감시, 교체, 받은편지함), `kirowatch`(점검, 보관) |
| `kiro-set-secret` | OpenAI 키와 claim code를 화면에 보이지 않게 VM에 넣는다 | 사람이 `sudo`로 |
| `setup_vm.sh` | 계정, 폴더, 권한, 서비스를 만든다. 다시 돌려도 키와 상태는 남는다 | root |
| `systemd/` | 킷, 전문가 서버, 감시·점검·보관 타이머 | |
| `test_expert_server.py`, `test_kiro_ops.py` | 가짜 OpenAI와 가짜 에이전트 폴더로 하는 시험(키도 돈도 들지 않음) | PC나 VM 어디서나 |

시험: `python3 test_expert_server.py`, `python3 test_kiro_ops.py`

지키는 것: 키, 토큰, 지갑 키, claim code, 앱 접속 코드는 저장소에 넣지 않고 화면에 찍지 않는다. 킷이 찍는 앱 링크는
root만 읽는 `/var/log/kiro/kit-stdout.log`로 간다. 호출 기록에는 메시지 내용이 없다.
