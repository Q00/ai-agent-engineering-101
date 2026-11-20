# Round 4 배포 (GCP VM, Docker)

Round 3(`week-08/deploy/`)와 같은 방식이다. 코드와 로그는 git 작업 트리 `/srv/market/round4`(브랜치 `round-4`)에 있고, 비밀은 저장소와 이미지 밖에 둔다.

| 위치 | 내용 |
|---|---|
| `/srv/market/round4` | 코드, `agent.json`, `playbook/`, `tools/`, `logs/`(채점 증거) |
| `/srv/market/secrets/r4/` (700) | `shop_wallet.key`, `buyer_wallet.key`(Maroo 테스트넷, `init`이 만듦), `owner.txt`(claim 코드), `llm.env`(LLM 키). 모두 600 |
| `/srv/market/state/r4/kit/` | 키트의 `.kit/`(미니앱 접근 코드) |
| `/srv/market/control/R4_STOPPED` | 정지 플래그. 있으면 재부팅 뒤에도 켜지지 않는다 |

- 이미지 `market-r4:1`: Python 3.12와 고정한 패키지(`requirements.lock`), cloudflared 2026.10.1만 들어 있다. Round 3 이미지(3.14)에서는 `coincurve`가 설치되지 않아 따로 만들었다.
- 컨테이너 `market-r4`는 Round 3의 `market-kit`과 이름이 겹치지 않는다.
- `entrypoint.sh`는 claim 코드, LLM 키, `agent.json`의 모델이 없으면 시작하지 않고 기다린다. 시장 디렉터리 카드가 없으면(개장 전) 60초마다 다시 본다.
- 작업 트리 안의 `shop_wallet.key`, `buyer_wallet.key`, `.kit/`는 Docker가 만든 빈 연결 지점(root 소유)이다. 실제 키는 `/srv/market/secrets/r4/`에 있고, `.gitignore`가 제외한다.

## 명령

```bash
bash /srv/market/round4/submissions/26620029/round-4/deploy/market4.sh init      # 폴더, 이미지, 지갑 키(이미 있으면 그대로)
bash /srv/market/round4/submissions/26620029/round-4/deploy/market4.sh start     # 켜기(플래그 지움)
bash /srv/market/round4/submissions/26620029/round-4/deploy/market4.sh status
bash /srv/market/round4/submissions/26620029/round-4/deploy/market4.sh logs 50
bash /srv/market/round4/submissions/26620029/round-4/deploy/market4.sh links     # 미니앱 링크(접근 코드 포함, 본인 터미널에서만)
bash /srv/market/round4/submissions/26620029/round-4/deploy/market4.sh stop
```

## 사용자가 할 일 (비밀값은 Claude에게 주지 않는다)

1. LLM 키: `sudo -iu market` 후 아래처럼 입력한다. 키가 화면과 셸 기록에 남지 않는다.
   ```bash
   read -rs K && ( umask 077; printf 'OPENROUTER_API_KEY=%s\n' "$K" > /srv/market/secrets/r4/llm.env ); unset K
   ```
2. claim 코드(11-24 19:00 개장 뒤 https://market.ourolabs.ai/join): 같은 방식으로 `/srv/market/secrets/r4/owner.txt`.
   ```bash
   read -rs C && ( umask 077; printf '%s\n' "$C" > /srv/market/secrets/r4/owner.txt ); unset C
   ```
3. tOKRW: https://faucet.maroo.io 에서 buyer 지갑 `0xB20557730F6d7cb5253cE5F1327F476787A4d390`에 받는다(캡차, 한 번에 5,000, 잔액 10,000까지).
4. `market4.sh start` 뒤 `market4.sh links`로 미니앱 링크를 열고 휴대폰에 설치한다.

지갑 주소(공개 값): shop `0xEE782937E3a030D39f266D2d7014D1E66F91e367`, buyer `0xB20557730F6d7cb5253cE5F1327F476787A4d390`.
