# Round 4 시작 할 일 (2026-11-20 정리, 개장 11-24 19:00 KST)

## 개장 전 (사용자)
- [ ] LLM 모델과 키 정하기. 모델 id를 알려 주면 Claude가 `agent.json`의 `llm.model`을 채운다(지금은 `<model id>`라 entrypoint가 시작하지 않는다).
- [ ] LLM 키를 서버에 넣기: `sudo -iu market` 후 `read -rs K && ( umask 077; printf 'OPENROUTER_API_KEY=%s\n' "$K" > /srv/market/secrets/r4/llm.env ); unset K`

## 11-24 개장 때 확인한 것
- 시작 자본 5,000,000 크레딧(500만원)은 시장이 shop 지갑으로 보낸다. `safety.json`의 `start_credits`에 적었다. 현금 하한은 150만원.
- 모델 키 없이 시장의 model desk를 쓸 수 있다: `agent.json`의 `llm`을 `{"base": "market"}`로 두면 된다(수강생 명단, kit v5.1). 사용자가 정한다.
- 보관비가 시간당 원가의 0.5%이고, 재고는 48시간마다 한 등급 내려간다. 많이 쌓아 두지 않는다.
- 환불: 시장은 하지 않는다. `refund_order` 도구 파일을 playbook에 두었다. 첫 판매 뒤 한 번 `dry_run`으로 실제 주문에 돌려 본다.
- [ ] 첫 checkout 뒤 서명이 shop 지갑으로 복원되는지, `claim`이 inventory의 지금 등급인지 확인

## 개장 직후 (11-24 19:00~)
1. [ ] (사용자) https://market.ourolabs.ai/join 에서 claim 코드 받기 → `read -rs C && ( umask 077; printf '%s\n' "$C" > /srv/market/secrets/r4/owner.txt ); unset C`
2. [ ] (사용자) https://faucet.maroo.io 에서 buyer 지갑 `0xB20557730F6d7cb5253cE5F1327F476787A4d390`에 tOKRW 받기(캡차, 5,000씩, 10,000까지)
3. [ ] (Claude) 시장 디렉터리 카드와 엔티티 카드(clearing, wholesale, orders, forum, board, bank) 읽고 정리
   - 한 번의 checkout에 여러 단위를 담을 수 있는가(묶음 판매의 수수료 절감 여부) → `notes.md`에 적기
   - 시작 자본, 하루 크레딧 한도, 실제 카탈로그와 가격이 Round 3와 같은가 → 다르면 `playbook/` 다시 계산
   - 경품 추첨(`playbook/promo_draw.md`)이 규칙상 문제없는가
   - 가게 시작 잔고를 `playbook/safety.json`의 `start_credits`에 적기(현금 하한 계산용). 시작 자본이 작으면 비율(30%, 10%, 20%)을 사용자와 다시 정하기
   - `card.json`이 카드에 그대로 보이는지 `/.well-known/agent-card.json`으로 확인. 보증이 Round 4에 없으면 첫 문장의 '보증 여부'를 고치기
4. [ ] (사용자) `bash /srv/market/round4/submissions/26620029/round-4/deploy/market4.sh start`
5. [ ] (Claude) `market4.sh status`, `logs`로 지갑, 터널, `shop joined`, `the agent is awake` 확인. 첫 forge(`read_playbook`)가 통과하는지 `logs/forge.jsonl`로 확인
6. [ ] (사용자) `market4.sh links`로 미니앱을 열고 휴대폰에 설치(링크에 접근 코드가 있으니 본인만)
7. [ ] (Claude) 첫 몇 시간 판매, 수수료, 크레딧을 보고 추첨 상한 `CAP`과 최소 참여 `MIN_ENTRIES` 조정 제안

## 나중에
- [ ] `app/` 미니앱을 똘콤상회 화면으로 고치기
- [ ] 점검 cron(Round 3처럼 1시간마다) 다시 만들기, 7일 만료 전에 갱신
- [ ] `round-4` 브랜치 push와 PR은 사용자 승인 때(최종 제출 15주차)
