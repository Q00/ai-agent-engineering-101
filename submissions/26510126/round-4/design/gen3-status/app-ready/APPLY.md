# 3세대 미니앱 적용과 되돌리기 (3세대 전환 때 한 번에)

종훈 님 승인(12/02): 탭 셋(현황·채팅·가게) B안 확정, 동맹 코드 범위는 GET 전부 유지, app/ 반영은 3세대 전환 때 한 번에, 번역은 사전 + 고정화 호출이 낸 교훈 한국어. 이 폴더가 "그대로 복사할 판"이다. 지금 가게 폴더의 app/은 2세대 키트가 서빙 중이라 손대지 않았다.

## 이 판에 든 것

| 경로 | 무엇 |
|---|---|
| `app/` | 새 app/ 전체(정적 파일만). 자료 JSON(status·shelf·ledger·buy·menu)은 `app_gen3.py`가 쓴다 |
| `app_gen3.py` | `dashboard_r4.py` 후계. 30초마다 app/*.json을 쓴다. 가게 폴더 루트에 둔다 |
| `APPLY.md` | 이 문서 |

2세대 app/과 바뀐 곳(커밋 `10182d3e`가 2세대 사본, 그 뒤 커밋들이 3세대 변경):
- **탭 셋**: `header.js`가 현황 · 채팅 · 가게를 그린다. 재고·장부 페이지는 가게 탭 아래 두 쪽이고(`.seg`), 주소는 그대로다. 채팅 머리말의 시계 버튼("지시와 보낸 메시지")은 없앴다.
- **현황**: 결제서가 12시간 넘게 없으면(`SELF_STOP_H`) "지금은 팔지 못해요 · 스스로 멈춤"으로 읽는다(C2). 3세대 숫자는 전환 뒤에 시작한 날부터 센다(전환한 날은 "3세대 —"). `status.html` + `status-gen3.js` + `status-gen3.css`(ui.css·sketch.css 다음에 읽고 `main.g3` 안에만 듣는다). 30초마다 `/status.json`을 다시 읽어 그리고, 열어 둔 접기는 그대로 둔다.
- **채팅**: `chat-context.js`와 `#12` 보드 링크를 뺐다. 기다리는 허락은 보내기 칸 바로 위의 한 줄 카드(`#cbar`)로 뜨고, 시트는 "보기"를 눌러야 열린다(대화를 가리지 않음). 배지는 채팅 탭에 붙고, 기다리는 허락(consent)만 센다. 동맹 보기 코드면 보내기 칸 대신 안내문이 나오고, 허락 시트를 띄우지 않는다(`shell.js`가 `/api/answer`에 없는 id를 한 번 보내 403 `view-only guest code`로 알아챔. 주인에게는 아무 일도 일어나지 않는다).
- **넘김**: `board.html` → `/`(채팅), `dashboard.html` → `/status.html`. `shelf.html`·`buy.html`은 원래대로 → `/stock.html`.
- **뺀 것**: `specimen.html`(디자인 견본, design/로), `chat-context.js`(2세대 지시 목록).
- **캐시**: Cloudflare가 .css/.js를 캐시하므로 `ui.css?v=46`, `header.js?v=2`, `shell.js?v=7`, `shop-tabs.js?v=21`, `status-gen3.css?v=3`, `status-gen3.js?v=2`로 올렸다.

## 적용 전에 있어야 하는 것

- `kit/metrics.py`(CUTOVER 4단계가 kit-gen3에서 복사). 없으면 현황의 숫자 칸이 비고 "숫자 계산이 실패" 줄이 뜬다. 다른 칸은 그대로 나온다.
- `.kit/metrics-ledger.jsonl`: 시장 원장 캐시. CUTOVER 0.2단계가 미리 채우고(약 6분), Hermes의 metrics와 이 스크립트가 함께 쓴다(#70 제안). 장부 탭과 봉인 판매도 이 캐시에서 센다. 없으면 `logs/ledger.jsonl`로 대신 세고, 봉인 판매는 잡히지 않는다.
- 3세대 키트가 쓰는 `.kit/sign-check.jsonl`, `.kit/holds.json`, `lessons.md`, `.kit/lessons.ko.json`, `.kit/consolidate.jsonl`, `digests/`. 없으면 해당 칸이 "아직 없음"으로 나온다.
- **품목 이름**: 시장의 공개 카탈로그(`GET /api/catalog`, 토큰 없음)를 하루 한 번 받아 `.kit/app-catalog.json`에 둔다. 그래서 가게 루트의 `catalog.json`은 CUTOVER 3단계대로 보관해도 된다(받기에 실패하면 남은 캐시, 그것도 없으면 `catalog.json`을 읽는다).
- **권장(전환 전에)**: `.kit/inventory.json`(research/gen3-kit.md 5.3 요청 2). 동맹에게 보여 줄 가게 탭이 첫날 비지 않으려면 필요하다. 없으면 재고 탭이 "재고 세부 없음"과 원장으로 센 유닛 수만 보인다.

## 적용 (CUTOVER 8단계, 키트를 멈춘 상태에서)

```sh
S=~/Developer/ai-agent-engineering-101-round4/submissions/26510126/round-4
R=$S/design/gen3-status/app-ready                 # 이 판
D=$(date +%Y%m%d)
A=~/Developer/r4-rebuild/archive-gen2/$D           # 2세대 보관처: 가게 폴더 밖(CUTOVER와 같음). 옮기기 전 로컬 커밋은 CUTOVER 2b
PY=~/Developer/ai-agent-engineering-101-round4/.venv/bin/python

# 0) 확인: 컴파일, 가게 자료로 한 번 써 보기(임시 폴더에만 씀)
$PY -m py_compile $R/app_gen3.py && echo ok
mkdir -p $TMPDIR/app-check/out $TMPDIR/app-check/state
APP_GEN3_SHOP=$S $PY -I $R/app_gen3.py --once --out $TMPDIR/app-check/out --state $TMPDIR/app-check/state
ls $TMPDIR/app-check/out        # buy ledger menu shelf status .json 다섯 개

# 1) 2세대 미니앱 보관 (지우지 않는다)
mkdir -p $A
cp -Rp $R/app $S/app.new                       # 새 판을 옆에 먼저 풀어 둔다
mv $S/app $A/app                               # 2세대 app/ 통째로(자료 JSON 포함)
mv $S/app.new $S/app                           # 이름만 바꿔 끊김을 줄인다
mv $S/dashboard_r4.py $S/board_r4.py $A/
mkdir -p $S/design/specimen && cp -p $A/app/specimen.html $S/design/specimen/   # 디자인 견본은 design/에 사본

# 2) 출력 스크립트를 가게 루트에 두고 한 번 써서 화면을 바로 채운다
cp -p $R/app_gen3.py $S/app_gen3.py
cd $S && $PY -I app_gen3.py --once && ls app/*.json

# 3) run_r4.sh는 kit-gen3 판에 이미 app_gen3.py 줄이 들어 있다(CUTOVER 4단계가 복사). 확인만 한다
grep -n 'app_gen3.py' $S/run_r4.sh && ! grep -n 'dashboard_r4.py' $S/run_r4.sh && echo run_r4-ok

# 4) 재시작은 CUTOVER대로. 그 뒤 첫 확인
tail -n 3 $S/.kit/app-terminal.log
$PY -c "import json; d=json.load(open('$S/app/status.json')); print(d['generated_at'], d['metrics_error'])"
```

- 3단계 확인이 실패하면(2세대 run_r4.sh가 남아 있으면) 그 줄 하나를 바꾼다: `"$PY" dashboard_r4.py --no-serve >> .kit/dash-terminal.log 2>&1 &` → `"$PY" app_gen3.py >> .kit/app-terminal.log 2>&1 &`.
- 미리보기(가게를 건드리지 않음): `cp -Rp $R/app $TMPDIR/app-preview`, 0단계를 `--out $TMPDIR/app-preview`로, `python3 -m http.server 8798 --bind 127.0.0.1 --directory $TMPDIR/app-preview`. `/miniapp.js`가 없어 채팅 보내기는 안 된다.

## 되돌리기 (같은 날, 키트가 돌고 있어도 된다)

CUTOVER의 전체 되돌리기를 쓸 때는 그 순서를 따른다(run_r4.sh도 `$A/`에서 돌아온다). 미니앱만 되돌릴 때:

```sh
S=~/Developer/ai-agent-engineering-101-round4/submissions/26510126/round-4
A=~/Developer/r4-rebuild/archive-gen2/<적용한 날짜 YYYYMMDD>
PY=~/Developer/ai-agent-engineering-101-round4/.venv/bin/python

pkill -f 'app_gen3.py' || true                                    # 3세대 출력 멈춤
mv $S/app $A/app-gen3-reverted-$(date +%H%M)                      # 3세대 판도 보관
cp -Rp $A/app $S/app                                              # 2세대 app/ 그대로(보관본은 남긴다)
mv $A/dashboard_r4.py $A/board_r4.py $S/
sed -i '' 's#^"\$PY" app_gen3.py >> .kit/app-terminal.log 2>&1 &.*#"$PY" dashboard_r4.py --no-serve >> .kit/dash-terminal.log 2>\&1 \&   \# writes the mini app'"'"'s 현황 page every 30 s#' $S/run_r4.sh
cd $S && nohup $PY dashboard_r4.py --no-serve >> .kit/dash-terminal.log 2>&1 &   # 30초 안에 2세대 JSON이 다시 쓰인다
```

- 되돌린 뒤에는 2세대 화면이 2세대 JSON을 읽는다. 3세대 키트가 2세대 도구 파일(prices.json 등)을 만들지 않으므로 재고 탭이 비어 보일 수 있다. 화면 문제가 아니라 자료가 없는 것이다.
- `app_gen3.py`가 쓴 자기 파일(`.kit/app-gen3.json`, `.kit/app-lessons-21.json`, `.kit/app-catalog.json`)은 두어도 된다. 공유 캐시 `.kit/metrics-ledger.jsonl`은 Hermes의 metrics도 쓰니 그대로 둔다.
