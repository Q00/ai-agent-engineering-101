"""Hard limits of the lee-sungsoo meta agent (layer 2 on labpc).

Every limit here is enforced by code, after the model has answered. The model only proposes; cycle.py passes the
proposal through these checks and through `deploy.py --check`, and nothing is deployed when any check returns a
violation. All functions are pure (no network, no file writes), so tests/test_limits.py can exercise them.

A violation is a tuple (code, message). The codes are listed in README.md.
"""

import ast
import collections
import difflib
import hashlib
import json
import re

import forum_policy
import toolsource

# ---- numbers (owner decisions 2026-12-01 22:40 and 2026-12-02; never loosen without the owner) ----
# Owner 2026-12-03 ("이대로 풀기", Orca item 23, events e532/e537) removed five of them: the 56,000-char goal cap
# (goal_size; the watchdog's timeout_rise watches the cost instead), the 2,500-char change cap (delta_size), the 4 deploys
# in 24 h (deploy_rate), block_lost, and the watch/hold wait (one_at_a_time now waits only for the newest deploy's
# 10-minute check). The numbers below are kept only for the digest, which shows them as history.
MAX_STRATEGY_DEPLOYS_PER_KST_DAY = 2
GOAL_REF_CHARS = 56000  # former goal cap; v1.43 (58k) timed out in forge. Not a limit now.
MIN_GAP_S = 9000  # minimum deployment gap (2.5 hours)
WINDOW_MARGIN_S = 90  # never inside a supply window or within 90 s of one
HOLD_MAX_H = 6  # the evaluation window of a deploy (hold_hours in the answer, eval_h in deploys.json): 1 to 6 h
PROTECTED_TOOLS = (
    "shop_desk",
    "refund",
)  # never in a rebuild/retire list (customer path, money path)
MAX_TOOLS_PER_DEPLOY = 2
HARNESS_APPROVAL = "shop_harness_overhaul"
HARNESS_RELEASES = {'v1.112': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-08: 그 방향으로 설계안 만들고 구현되는 대로 바로 적용',
            'reason': '가게 하네스 전면 개선 3단계 fast 배포',
            'sha256': '845c0785709b361cad835ea4f2707a90bda405056b454c145d5317d20f9f4488',
            'base_sources_sha256': '89ef36abe2d8af54ab33ec184937b3f17f5ac84b437230ab37539324d76e6f44',
            'base_agent_sha256': '1117ff044f5939703e593445461e525b5143c560d2808881affc8771522bd0be',
            'base_goal_sha256': '537658465fd0bb9024bcdfa466fcdffebc425b53ded0409c66c8c5246492ad09',
            'tools': ['book_check',
                      'card_writer',
                      'customer_book',
                      'demand_map',
                      'forum_post',
                      'forum_watch',
                      'inventory_sync',
                      'look',
                      'market_trend',
                      'memo',
                      'plan',
                      'policy',
                      'price_rule',
                      'regular_model',
                      'restock',
                      'score'],
            'prev': 'v1.111'},
 'v1.113': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-08: 그 방향으로 설계안 만들고 구현되는 대로 바로 적용',
            'reason': '가게 하네스 전면 개선 3단계 fast 배포',
            'sha256': 'adccff3c794c9c8bd78c3e4ef409c1998bd9050b4d9c1da7edb950ac7ebcd349',
            'base_sources_sha256': '78d1cd5930991dba9dcb0adb206263811e31eb259966aad0746549c4c20bd1fe',
            'base_agent_sha256': '088e1481f48b308059683dd61db106a043bf2cc219aadd3ce8ac12f6a9419e02',
            'base_goal_sha256': 'a314247adf9c25bb317a0568d80c934538ca93e56c399ed3e6c6cf21bd76de75',
            'tools': ['buy', 'customers', 'forum', 'note', 'price', 'price_rule', 'restock'],
            'prev': 'v1.112'},
 'v1.114': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-08: 그 방향으로 설계안 만들고 구현되는 대로 바로 적용',
            'reason': '가게 하네스 전면 개선 3단계 fast 배포',
            'sha256': '0e172a7ec222bba28c8bbe135c1d9e61b142d077cde71f8e2d31e317459427c2',
            'base_sources_sha256': 'bbdcf0fde559dcd16aa588e220075fcbf784687f93708ffcada810a7171214fb',
            'base_agent_sha256': 'dc89de7452b9c86552b97673a88b056d4a1331a602fd22258dae05d9ce0ac2c7',
            'base_goal_sha256': '5e9e49b9762d594bfd182eae0684b87535922745e9cb9b36f4b7721acb44bccb',
            'tools': ['look'],
            'prev': 'v1.113'},
 'v1.117': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-08: 그 방향으로 설계안 만들고 구현되는 대로 바로 적용',
            'reason': '가게 하네스 전면 개선 3단계 fast 배포',
            'sha256': 'cf69dea6d8739e0ae5891843949cce5ba2da233634eb50acd1ad0642b2eb897c',
            'base_sources_sha256': 'c257ed4ef8b1f6ec87c91905cb3ab089a6cd417abd84279b3ee1667b8187c720',
            'base_agent_sha256': 'dc89de7452b9c86552b97673a88b056d4a1331a602fd22258dae05d9ce0ac2c7',
            'base_goal_sha256': '5e9e49b9762d594bfd182eae0684b87535922745e9cb9b36f4b7721acb44bccb',
            'tools': ['customers', 'look'],
            'prev': 'v1.116'},
 'v1.117a': {'kind': 'shop_harness_overhaul',
             'message': '12-08 23:10 재시도 및 23:16 도구별 격리 승인',
             'reason': '실자료 복사 dry 확인과 위반 분석 도구 개별 격리',
             'sha256': '4452db5543556f040fe87ec85e6ddc5c5d12a283f1b9c3659a3b0f5eb62f692d',
             'base_sources_sha256': 'c257ed4ef8b1f6ec87c91905cb3ab089a6cd417abd84279b3ee1667b8187c720',
             'base_agent_sha256': 'dc89de7452b9c86552b97673a88b056d4a1331a602fd22258dae05d9ce0ac2c7',
             'base_goal_sha256': '5e9e49b9762d594bfd182eae0684b87535922745e9cb9b36f4b7721acb44bccb',
             'tools': ['customers', 'look'],
             'prev': 'v1.116'},
 'v1.118': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-08 23시대: 근본 개선 정리 및 판매점 고정 결제 상한 제거 승인',
            'reason': '관찰 전용 도구·메타, 미사용 구성 보존, watchdog, 매입 결제 상한 제거',
            'sha256': 'dc547e4abf5c5ea75d203aba91083e6dcc23e978b535ed7a7b8973225ecd3444',
            'base_sources_sha256': 'd9bb708cb30eb47e6df33433327c589bf713a8a38aefb16a828e291f5d2f53be',
            'base_agent_sha256': 'ff532526c11d791b7377019cb9afa693fb097c7f05e7850833a1630567014df4',
            'base_goal_sha256': '11f19ed8ccb346067178876ea5ace38f4df2cff03f6f351e8af916836f05367a',
            'tools': ['buy', 'customers', 'forum', 'look', 'note', 'price', 'restock'],
            'prev': 'v1.117a'},
 'v1.119': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 정리 및 3단계 뒤 읽기 전용 통계 도구를 별도 fast 배포',
            'reason': '관리 stats 도구 한 개와 공통 통계 계산',
            'sha256': '2e2d92e57a4e991669de6aa378e55358e000c05a46028f1e5d7a26a52a53fef3',
            'base_sources_sha256': '31b2be81cb6f528cf632da94557fcb3e6cbd585029925436152ac7cdf1cf187d',
            'base_agent_sha256': 'cde0be5b54a7676f49c2ad0209c263648550627cf175db1459ab95d2905da546',
            'base_goal_sha256': 'ac4e9a22e7a3616a807bd9450af0d6858ab45be0fd233de50e2fae3ef59bab33',
            'tools': ['stats'],
            'prev': 'v1.118'},
 'v1.120': {'kind': 'shop_harness_overhaul',
            'message': '2026-12-09: 조정자 look 표본 회귀 수정 및 fast 오류 수정 승인',
            'reason': 'look 입력 안내, 공급 초와 개장 시각, 중복 관찰 정정',
            'sha256': '8a4a32265a11dab74432697a58e162e9479c27bc229164c030368a59b7de91c9',
            'base_sources_sha256': 'f8dd5708d10b45bd81e9503d025fd348fc67a07d41277917f79b45c563eb5cd8',
            'base_agent_sha256': '4fc14d3eae1a5032aeeefd7f857112f1e74625e04b229d47f8900c8af17ddfb2',
            'base_goal_sha256': '4494155878e06d34b058e93a89278e787d060b4935242f68689d224a7c69cb90',
            'tools': ['look'],
            'prev': 'v1.119'},
 'v1.121': {'kind': 'shop_harness_overhaul',
            'message': '2026-12-09: 조정자 매입 수량 및 시세 조회 회귀 긴급 fast 오류 수정 승인',
            'reason': '쌀 요청 수량, 첫 90초·25% 예산, 견적 및 시세 결과',
            'sha256': '5d043c1cba0f70058ee12326d03a466df62eb470686488573f5f795c06088b4b',
            'base_sources_sha256': '06de49868f6deb2efb02db43d66237c937aff7172aa2e7b2e37822a5ea687228',
            'base_agent_sha256': '4fc14d3eae1a5032aeeefd7f857112f1e74625e04b229d47f8900c8af17ddfb2',
            'base_goal_sha256': '4494155878e06d34b058e93a89278e787d060b4935242f68689d224a7c69cb90',
            'tools': ['buy', 'price', 'restock'],
            'prev': 'v1.120'},
 'v1.122': {'kind': 'shop_harness_overhaul',
            'message': '2026-12-09: 조정자 공급 기상 회귀 fast 오류 수정 승인',
            'reason': '도구 결과 시점 공급 관찰과 매입 도구 미호출 창 계측',
            'sha256': '22478247dbd6c8d71d6db8bcd7b2fbd1941936bd851b7e2672247bd2df27c52e',
            'base_sources_sha256': '88d34dea2c0c261aafbc868aeb4165359ef3a837b19ad5c2aa074cfc34879cd8',
            'base_agent_sha256': '4fc14d3eae1a5032aeeefd7f857112f1e74625e04b229d47f8900c8af17ddfb2',
            'base_goal_sha256': '4494155878e06d34b058e93a89278e787d060b4935242f68689d224a7c69cb90',
            'tools': ['buy', 'customers', 'forum', 'look', 'note', 'price', 'stats'],
            'prev': 'v1.121'},
 'v1.123': {'kind': 'shop_harness_overhaul',
            'message': '2026-12-09: 공급 예약을 기존 관리 도구에서 단일 집행하도록 승인',
            'reason': '다음 창 예약, 선택 등급 검증 및 창당 단일 집행',
            'sha256': 'b896bcb777dbc06bf3994c39fc72e8d4371c2b4d4f75594b28676f2272cb14c8',
            'base_sources_sha256': '3d06dd5a88b0ce4c24b5745e7e685c0aa1210460e4209a74e3b6abad22a53123',
            'base_agent_sha256': '4fc14d3eae1a5032aeeefd7f857112f1e74625e04b229d47f8900c8af17ddfb2',
            'base_goal_sha256': '4494155878e06d34b058e93a89278e787d060b4935242f68689d224a7c69cb90',
            'tools': ['buy', 'customers', 'forum', 'look', 'note', 'price', 'restock', 'stats'],
            'prev': 'v1.122'},
 'v1.123a': {'kind': 'shop_harness_overhaul',
             'message': '2026-12-09: 복원 기동 600초 확인 후 동일 예약 코드 fast 재시도 승인',
             'reason': '동일 예약 코드 및 단발성 데스크 502·503·504 경보 처리',
             'sha256': 'b896bcb777dbc06bf3994c39fc72e8d4371c2b4d4f75594b28676f2272cb14c8',
             'base_sources_sha256': '3d06dd5a88b0ce4c24b5745e7e685c0aa1210460e4209a74e3b6abad22a53123',
             'base_agent_sha256': '4fc14d3eae1a5032aeeefd7f857112f1e74625e04b229d47f8900c8af17ddfb2',
             'base_goal_sha256': '4494155878e06d34b058e93a89278e787d060b4935242f68689d224a7c69cb90',
             'tools': ['buy', 'customers', 'forum', 'look', 'note', 'price', 'restock', 'stats'],
             'prev': 'v1.122'},
 'v1.124': {'kind': 'shop_harness_overhaul',
            'message': '2026-12-09: 공급 창이 열린 상태의 문구를 fast 정정하도록 승인',
            'reason': '현재 열린 공급과 미래 개장까지의 초를 명확히 구분',
            'sha256': 'f1726c2b8f63869c87f9eb36e4b14a350bd6a26a1a566d49c6016ebbca206460',
            'base_sources_sha256': '68ddf6b44ba23772c327f7e8db67c55b8f28c95b7177671ece8adef212e23022',
            'base_agent_sha256': '6186ecba349d78c66903dbdbe38bbec058e752005855a4dba97761750f6c8d4c',
            'base_goal_sha256': 'cf460273f31a86a3223deb1e32d32c2d3c318f20cb803027f88c0fc73f5acc55',
            'tools': ['look'],
            'prev': 'v1.123a'},
 'v1.125': {'kind': 'shop_harness_overhaul',
            'message': '2026-12-09: 늦은 매입 자동 예약과 취소 가능한 반복 주문의 fast 수정 승인',
            'reason': '공급 창 이후 요청 자동 예약과 반복 주문',
            'sha256': 'de9110a9eabed0156f7a93f50486a9cefcc226002082d5d5c5a49195b270f55a',
            'base_sources_sha256': 'e83223ca4863cdc3e63169226979fe6d72e97b2d356c157a825338c3aebdae04',
            'base_agent_sha256': '6186ecba349d78c66903dbdbe38bbec058e752005855a4dba97761750f6c8d4c',
            'base_goal_sha256': 'cf460273f31a86a3223deb1e32d32c2d3c318f20cb803027f88c0fc73f5acc55',
            'tools': ['buy', 'look'],
            'prev': 'v1.124'},
 'v1.126': {'kind': 'shop_harness_overhaul',
            'message': '2026-12-09: 잘못 입력한 품목의 단독 제외와 견적 근거 확인을 fast 승인',
            'reason': '유효 매입 품목 실행과 거절 견적 근거 보존',
            'sha256': '92d395bc763b1c0023071a969b406c0a225bad03d0dbb6514204e731273fe229',
            'base_sources_sha256': 'e83223ca4863cdc3e63169226979fe6d72e97b2d356c157a825338c3aebdae04',
            'base_agent_sha256': '6186ecba349d78c66903dbdbe38bbec058e752005855a4dba97761750f6c8d4c',
            'base_goal_sha256': 'cf460273f31a86a3223deb1e32d32c2d3c318f20cb803027f88c0fc73f5acc55',
            'tools': ['buy', 'restock'],
            'prev': 'v1.125'},
 'v1.126a': {'kind': 'shop_harness_overhaul',
             'message': '2026-12-09: v1.124 복구 검증 뒤 예약 및 품목 수정과 선언 휴면 감시를 재배포 승인',
             'reason': '기한 지난 주문 예약, 반복 예약, 유효 품목 실행 및 선언 휴면 종료 유예',
             'sha256': 'c09ee05e6c7464837b28e395a06033a433cc0195df71509ac425576db77e4a8d',
             'base_sources_sha256': 'e83223ca4863cdc3e63169226979fe6d72e97b2d356c157a825338c3aebdae04',
             'base_agent_sha256': '6186ecba349d78c66903dbdbe38bbec058e752005855a4dba97761750f6c8d4c',
             'base_goal_sha256': 'cf460273f31a86a3223deb1e32d32c2d3c318f20cb803027f88c0fc73f5acc55',
             'tools': ['buy', 'look', 'restock'],
             'prev': 'v1.124'},
 'v1.126b': {'kind': 'shop_harness_overhaul',
             'message': 'msg_9e78d8016653',
             'reason': 'Owner approved fast v1.126b on restored v1.123a after its 600 s check, with v1.124 '
                       'timing wording, reservation changes, and the new kit buy gate.',
             'sha256': '567b96faf64085894853dedd430c4498069ce2c09166bf5a372b45dbf0e65935',
             'base_sources_sha256': '68ddf6b44ba23772c327f7e8db67c55b8f28c95b7177671ece8adef212e23022',
             'base_agent_sha256': '6186ecba349d78c66903dbdbe38bbec058e752005855a4dba97761750f6c8d4c',
             'base_goal_sha256': 'cf460273f31a86a3223deb1e32d32c2d3c318f20cb803027f88c0fc73f5acc55',
             'tools': ['buy', 'look', 'restock'],
             'prev': 'v1.123a'},
 'v1.127': {'kind': 'shop_harness_overhaul',
            'message': 'msg_c209a90949fc',
            'reason': 'Owner requested restoring the leader cash and revenue differences from the public '
                      'board and ledger.',
            'sha256': 'd66d05873c8d13c1ba6229d5dae57fba737e909e433b4a9aa18866191cf517c6',
            'base_sources_sha256': 'fdd5d22883e9fe8397d5a5a7880e889c9db2cfb0d4b134fe0ca9b0dfe12b0193',
            'base_agent_sha256': '6186ecba349d78c66903dbdbe38bbec058e752005855a4dba97761750f6c8d4c',
            'base_goal_sha256': 'cf460273f31a86a3223deb1e32d32c2d3c318f20cb803027f88c0fc73f5acc55',
            'tools': ['look'],
            'prev': 'v1.126b'},
 'v1.128': {'kind': 'shop_harness_overhaul',
            'message': 'msg_5622108563b7',
            'reason': 'Owner, item 82, approved rice C stock cap 6, editable 0 to 6, without changing the '
                      'food floor or live margin.',
            'sha256': '3a602359190d7e59ea0c38a972d20b1b43b5c540c88ef0399a35e58d9dcc4433',
            'base_sources_sha256': '69fdae435c9360802fe979df40bcf85ccdf7d84cb18e94e8ea40f6a8f8748075',
            'base_agent_sha256': '6186ecba349d78c66903dbdbe38bbec058e752005855a4dba97761750f6c8d4c',
            'base_goal_sha256': 'cf460273f31a86a3223deb1e32d32c2d3c318f20cb803027f88c0fc73f5acc55',
            'tools': ['restock'],
            'prev': 'v1.127'},
 'v1.129': {'kind': 'shop_harness_overhaul',
            'message': 'msg_081a1ef70337',
            'reason': 'Owner asked to restore unit price coverage and verify shop desk offers on each '
                      'confirmed buy.',
            'sha256': '69dd970591a0bcc2c4a1a47bd103991e9003cd55467cdd40d1031f1e5aaabaa5',
            'base_sources_sha256': '97882bb2a6af659c0bec0d8294f3a8ed0464086af3d8926985988fdd93b1f544',
            'base_agent_sha256': '6186ecba349d78c66903dbdbe38bbec058e752005855a4dba97761750f6c8d4c',
            'base_goal_sha256': 'cf460273f31a86a3223deb1e32d32c2d3c318f20cb803027f88c0fc73f5acc55',
            'tools': ['buy', 'customers', 'forum', 'look', 'note', 'price', 'price_rule', 'stats'],
            'prev': 'v1.128'},
 'v1.130': {'kind': 'shop_harness_overhaul',
            'message': 'msg_d5a15b5daf5f',
            'reason': 'Owner asked to separate unoffered stock from stockouts and include verified demand in '
                      'the next buy.',
            'sha256': 'cde805f829dd4740be86cad0767db3d1027a457b06a96f89fe99cf801ee85d9b',
            'base_sources_sha256': 'a0acba57151d2d66e5ecc5fad35be7e952b00f57872befcc677add224cb5db89',
            'base_agent_sha256': '1c697357c00a8ed0f9e73d930e9fa1d21251d446c889e792ce06828596f4720e',
            'base_goal_sha256': '89f68b8f4cd86e9c5fff316917682f76c432aa4f97669d6ec3b5e47758163001',
            'tools': ['buy', 'demand_map', 'look', 'restock'],
            'prev': 'v1.129'},
 'v1.131': {'kind': 'shop_harness_overhaul',
            'message': 'msg_f901b68e2b3c',
            'reason': 'Owner asked for actionable failure flags, direct buy grade flexibility and a 6-hour '
                      'outcome alarm.',
            'sha256': '854ab82a612c7c0c42ba385bd77a0d86e3edf1354ce2e520af0cee7bb8bdc0a0',
            'base_sources_sha256': '7e893ed617fe17fee9b1ec2139063f09ba8ea35842357499d0c71281a28fcf73',
            'base_agent_sha256': '1c697357c00a8ed0f9e73d930e9fa1d21251d446c889e792ce06828596f4720e',
            'base_goal_sha256': '89f68b8f4cd86e9c5fff316917682f76c432aa4f97669d6ec3b5e47758163001',
            'tools': ['buy', 'forum', 'look', 'restock'],
            'prev': 'v1.130',
            'presentation_only': ['forum']},
 'v1.132': {'kind': 'shop_harness_overhaul',
            'message': 'msg_f901b68e2b3c',
            'reason': 'Owner asked to finish each purchase in one call without chasing the same grade quote.',
            'sha256': '3dbe9d3ffd68679dd21312782ac186538389b57c98a857f8ae99f9d927e3501c',
            'base_sources_sha256': '27bd4848669403adbc619efd8aa5e12e86f6cd8b4e9b71785cfaf88dbb3b82bb',
            'base_agent_sha256': '1c697357c00a8ed0f9e73d930e9fa1d21251d446c889e792ce06828596f4720e',
            'base_goal_sha256': '89f68b8f4cd86e9c5fff316917682f76c432aa4f97669d6ec3b5e47758163001',
            'tools': ['restock'],
            'prev': 'v1.131'},
 'v1.133': {'kind': 'shop_harness_overhaul',
            'message': 'msg_ed9e553f6c0d',
            'reason': 'Owner asked the meta tick to detect and triage health issues and to publish '
                      'transition experience.',
            'sha256': 'fb5e60e1d5b8e4adad8302150a568efaf0b245a1eb601932cff49e9449a44e2c',
            'base_sources_sha256': '11f9019ca4bfde42820c2b64b3c10d90894b33700c84a9d082e67921c5bae28c',
            'base_agent_sha256': '1c697357c00a8ed0f9e73d930e9fa1d21251d446c889e792ce06828596f4720e',
            'base_goal_sha256': '89f68b8f4cd86e9c5fff316917682f76c432aa4f97669d6ec3b5e47758163001',
            'tools': ['buy', 'look'],
            'prev': 'v1.132'},
 'v1.134': {'kind': 'shop_harness_overhaul',
            'message': 'msg_72942cbe7825',
            'reason': 'Owner limited a one-unit trial to a verified out-of-stock request with no grade '
                      'market price.',
            'sha256': '6c8603cd9e6ba800a8cdbaef627f3406d618a2d2634a1a09276fde3b2ffb693a',
            'base_sources_sha256': '9066fb9a319f4708a3676a337ea2feea44812f9d7e2dd383655667567ce503ab',
            'base_agent_sha256': '1c697357c00a8ed0f9e73d930e9fa1d21251d446c889e792ce06828596f4720e',
            'base_goal_sha256': '89f68b8f4cd86e9c5fff316917682f76c432aa4f97669d6ec3b5e47758163001',
            'tools': ['buy', 'look', 'price_rule', 'restock'],
            'prev': 'v1.133'}}

AUTONOMY_APPROVAL = "agent_autonomy"
SEALED_SALES = "sealed_sales"
SEALED_RELEASES = {
    "v1.84": (
        ('refund_check', 'customer_book'), "v1.79",
        "cd84ac19b9f28b04d700d267243921818791a51e256f97901989e756309aab50",
        "28b7437aba16d763773ca08f1769933d2683981ae634438251a652d5e4938ff9",
        "a96f22055da205c2c53aaf6dd41eba16d57d5f591c64e696e1646ea3fc36fc9e",
    ),
    "v1.85": (
        ('market_trend', 'forum_watch'), "v1.87",
        "95f705e6a91d816e84e989384803ea99dacfa0f2b8eef6d62c5dde18ad9521d4",
        "fca4e021a0b5c2a70435727255b6d25127dd39e96b31f7889985e8a8355cec63",
        "bf445ca1d1822dd6a81b7f0e8c90fad61fb940aea19055f52b83249f5372502c",
    ),
    "v1.86": (
        ('shop_desk',), "v1.85",
        "557c8edf5e91f333b9f7e596bc24ebe517c33e2023e417dacd1c1c9fb27bd6d1",
        "41e59636f78f672a7eda01cc965e590c4cc3351e8f9ec20439a11b46b8459cbc",
        "2508bd8c40895f22ca1dac80cb580addb8a9cb03dd42d2b520a64da85bf72ff4",
    ),
}
MISS_RESTOCK_APPROVAL = "miss_restock"
MISS_RESTOCK_HASHES = (
    "base_sha256", "base_agent_sha256", "base_tools_sha256", "sha256", "draft_sha256",
)
MISS_RESTOCK_RELEASES = {
    "v1.94": (
        ('policy', 'restock'), "v1.93",
        "3c38dcde297860e2127496112997191d5411283d003b4271ff6d5cae6b7bc796",
        "2b01d6024ba403a338d2eb3661d86de3ef1b21686ea54178d02cfbc0c31b0e39",
        "cac51a4a464f695bc987293856f8f6656473b51b95c7d7a3f5a452075d07fa1f",
        "1dcec032a8e5e068bc917946e369e7d749d56d8a8e70397e47cd1c5ec4b60e35",
        "3fbcbedfc389f28e7787c33d1648d63b191755c5dc6ad813345a4a85daf9ab06",
    ),
    "v1.90": (
        ('demand_map', 'policy'), "v1.89",
        "7889cb3410638f2c4fa97a79d2440dda7b26dada5cfa1ed28e55d51778a712e1",
        "7cf3c6d8eb68cd4ac758ee84da92703255c5cd030032236f2180ab65203332b8",
        "80e4fcbcd8f109dfe7d617cd6e972a1cb382b6e2bba93e74607c2f3f1c4e14fb",
        "9d18ad8d335f2e5f10d67f3648fba90b6ef3cfac7fe10af35cf3b0fd59f47785",
        "bf96c50eefab1d7d05daaef08e5dc274ebdf37108c02a74b2ede40a2f5daafbb",
    ),
    "v1.91": (
        ('restock',), "v1.90",
        "07892db02cff1a0cce711f012d808712f881a8111144bae361359631efae7852",
        "e90ddd72015977a3125a7856fab21493c3799828e6177e7a6c966c898d13800e",
        "3d6bfdf7a91f6cf885949e8ba70f5c79a6768535a08a54d2ac873ad6dbd4cb75",
        "ab38c9f41d71629cfe1e7703f89707d22c3c5728a09900041f4b5f4596ca3157",
        "ffa79e27c6bd47eeda6e67714b8ad8b3496d40eb9e1e819a399200be7040c9b2",
    ),
}
BLOCK_MAX_CHARS = 7500  # verbatim logic + test of one tool the model may write (kit answer cap);
# a block already above it may grow by 1% at most
BLOCK_HARD_MAX = 9000
# Owner item 49, Orca demand telemetry patch only.
APPROVED_SHOP_DESK_LOG = '9512e28b8906168d7743f519d0daf691b5f58f0980452065b629fd68804f2fd1'
# Exact B1 and v1.78 (logic + NUL + test) payloads for the queued logging-only change.
RESTOCK_QUOTE_LOG_PAYLOADS = (
    "ba70ab622d9f503be1a40223ed08a42399850c42b2bcd91975a3877afd2a8db7",
    "0bf30349b2485d830f52e54648f09ffc96c29fc27c58664e6fb49060c3fe8c67",
)
RESTOCK_POLICY_ORDER_VERSION = "v1.81"
RESTOCK_POLICY_ORDER_PAYLOADS = (
    "0bf30349b2485d830f52e54648f09ffc96c29fc27c58664e6fb49060c3fe8c67",
    "2dfee2ab9c5c85968b2c4d60fb051728c3cf7a9e0a2b7d170ea9e6c0f011458c",
)
GOODS_LONG_CLEARANCE_APPROVAL = 'goods_long_clearance'
GOODS_LONG_CLEARANCE_RELEASE = (
    'v1.102',
    'v1.101',
    'owner 2026-12-08 결정, Orca task_3261796ddbe8',
    '32f4c03938933a9a89b6ccbcc119cd4f5d3cb6401068c1a51dfb92125a3406f5',
    'a1321ae265767f7c04a1eed56c9abcfd4b425d837c2558b05368d4b6b1d28bc7',
    '1e1d391a5fbe8d586208a1fe3b6dbe9e19b068b78ac7bda8a7fe243fb1bc1bd8',
    'bfecd9a6a7123663fa2b8c9e578a810963e3829edc70cc024b72ea6c40109c7a',
    '98111ccd3050b240ab158faffe78b29aa79253800d24fa11f922c93b4d9ada7d',
)
RESTOCK_BREADTH_APPROVAL = "restock_breadth"
RESTOCK_BREADTH_RELEASE = (
    'v1.104', 'v1.103', 'msg_b19ef942433a',
    'd2a671a05818bb6b0bfa1f0f2d9dbdd36aea1c6c5c2190d956bf9b44951352d6',
    '8723fe646430a9c5738e61b6e0328c09f64297fcbcdd13d06669d76ab4950de9',
    '255bc8eff6c080436abef42a84ec62fd32cc86547e1fcf143ff39b015a56cd27',
    '9e977dcbfd2f1709ff97f8e1f635045f02ee82979298fe44cbf3243d1d74e9cf',
    'b50afcea864cc0a4e0825263439fcceb7497c59b5334d23263b21a0473271d99',
)
GOODS_C_COST_APPROVAL = "goods_c_cost_cap"
GOODS_C_COST_RELEASE = (
    'v1.110',
    'v1.109a',
    'owner 2026-12-08 결정, Orca task_88fe49eeb617',
    '537658465fd0bb9024bcdfa466fcdffebc425b53ded0409c66c8c5246492ad09',
    '1117ff044f5939703e593445461e525b5143c560d2808881affc8771522bd0be',
    '9e977dcbfd2f1709ff97f8e1f635045f02ee82979298fe44cbf3243d1d74e9cf',
    '3a8c07b5ce98d2503675b3545692129d8c2ea662b4e82d499e6fa7e12c1969da',
    '0abf9d826bdc88ff7d94919c57383d943cfb0d200d4af327420061a50dda2fb7',
)
RICE_C_GRADE_APPROVAL = "rice_c_grade_policy"
RICE_C_GRADE_TOOLS = frozenset({"policy", "restock"})
RICE_C_GRADE_BASE_SHA = "6083d090b99441c1e2c4df61bebb339c2b55971d1ff008684a6f4f5c42e309ea"
RICE_C_GRADE_DRAFT_SHA = "2dea36f534a9c1948d782db3b7ac1a9b7f687d645f62ff731d40f94cf61bfc6d"
RICE_MEDIAN_APPROVAL = "rice_purchase_median"
RICE_MEDIAN_VERSION = "v1.83"
RICE_MEDIAN_BASE_SHA = "2cac2aec43f9d40b7612af287d02167a20051e871a4fbca705c249a1b36621c6"
RICE_MEDIAN_DRAFT_SHA = "0ae881a8a2af022dc2b6e17fe40ca130030b59869784801356145fd2de63fac3"
RICE_PRICE_APPROVAL = "rice_price_raise"
RICE_PRICE_VERSION = "v1.87"
RICE_PRICE_TOOLS = frozenset({"price_rule", "restock"})
RICE_PRICE_BASE_SHA = "63835f9be8a62ef0383cea1e985f2a1322eb1c9026608e5410ac44063d5bf99c"
RICE_PRICE_DRAFT_SHA = "0b82e870ccaea9d6c838be8595dc5acbdb09bad7b03782fb8ee7982a459c4a38"
RICE_PRICE_EXPERIMENT = {
    "hours": 24,
    "baseline_hours": 24,
    "sku": "G08f8a849",
    "metrics": ["rice_units_sold", "rice_realized_margin", "shop_cash_sales_minus_purchases", "repeat_customer_retention"],
    "assessment": "Market expert",
    "rollback": "existing watchdog sales_half",
}
FAIL_RATE = 0.05  # a tool failing above this may be rebuilt
DRY_MIN_CYCLES = 8  # dry cycles required before a live deploy is possible
DRY_MIN_HOURS = 24
ROLLBACK_MAX_AGE_S = 86400  # layer 2 may roll back only a deploy younger than this
VERSION_RE = re.compile(r"v1\.([0-9]{2,})([a-z]?)")
TOOL_RE = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
ACTIONS = ("none", "deploy_queue", "deploy_new", "rollback")

# Sentences and code lines that carry the no-loss rule, the regular discount floor and the spend caps. Each must
# stay in the goal at least as often as in the live goal.
FROZEN_LINES = (
    "fl = math.ceil((cost + 210) / .99 / 10) * 10 if stuck or g == 'C' else cost * 1.03 + 300",
    "p = min(p, lp * .95); p = max(p, fl)",
    # Keep the legacy spelling for embedded restock goals.
    "'live margin %d' % lm if lm < (300 if p.get('trial') else 500) and not ((p['reg'] or p['anchor']) and lm > 0)",
    "'live margin %d' % lm if (lm <= 0 if p['reg'] or p['anchor'] else lm < (300 if p['trial'] else 500))",
    "'25%' if spent + z['total'] > cap",
    "3% 할인하되 원가×1.03+300 아래로 내리지 않는다",
    "다른 이유로는 절대 돈을 보내지 않는다",
)
# Tokens whose count may not grow: a new payment call, a kit or key reference.
NO_GROWTH_TOKENS = (
    "kit.pay",
    ".pay(",
    "'pay'",
    "/api/supply",
    "/api/forum",
    "sign_jwt",
    "agent_kit",
    "forge_runner",
    "market-kit",
    ".kit",
    ".key",
    "secrets",
    "claim_code",
    "subprocess",
    "os.system",
    "exec: true",
)
# A test may build its own stand-in kit (see stand_in_kits). Only these hosts may appear in one, in this form.
# This exception was decided by the Orca coordinator on 2026-12-02, not by the owner; it is to be reported to the
# owner before the loop goes live.
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")
LOOPBACK_URL_RE = re.compile(r"https?://(127\.0\.0\.1|localhost)(:\d{1,5})?(/[A-Za-z0-9._/-]*)?")
# Tokens whose count may not shrink: the shop's name and public address.
NO_SHRINK_TOKENS = ("lee-sungsoo", "<shop-public-url>")

def expected_tools(goal):
    """Tools named in the goal's per-run list (same regex as watchdog.py and measure.py)."""
    return toolsource.visible(goal)


def numbered_section(goal, name):
    """Text of the numbered tool section 'N) name: ...' up to the next numbered section or bracket heading line."""
    m = re.search(r"(?m)^\d+\) %s\b" % re.escape(name), goal)
    if not m:
        return ""
    n = re.search(r"(?m)^(\d+\) [a-z_]+|\[매 실행\]|\[하지 않을 것\])", goal[m.end() :])
    return goal[m.start() : m.end() + n.start()] if n else goal[m.start() :]


def dont_section(goal):
    i = goal.find("[하지 않을 것]")
    return goal[i:] if i >= 0 else ""


def blocks(goal):
    """Verbatim code blocks in the goal: {tool: {'logic': str, 'test': str}}.

    A block starts on the line after '[<tool> logic.py...]' and runs to '[<tool> test.py...]'; the test runs from
    the line after that marker to the next line that starts a numbered section, a bracket heading, or is empty.
    """
    out = {}
    for m in re.finditer(r"\[([a-z_]+) logic\.py[^\]\n]*\]", goal):
        tool = m.group(1)
        t = re.search(r"\[%s test\.py[^\]\n]*\]" % tool, goal[m.end() :])
        if not t:
            continue
        body = goal[m.end() : m.end() + t.start()]
        logic = body[body.find("\n") + 1 :] if "\n" in body else ""
        rest = goal[m.end() + t.end() :]
        rest = rest[rest.find("\n") + 1 :] if "\n" in rest else ""
        lines = []
        for line in rest.split("\n"):
            if not line.strip() or re.match(r"\d+\) [a-z_]+|\[", line):
                break
            lines.append(line)
        out[tool] = {
            "logic": logic.rstrip("\n") + "\n",
            "test": "\n".join(lines) + "\n",
        }
    return out


def changed_tools(live_goal, new_goal):
    """Tools whose verbatim block differs between the two goals (new blocks included)."""
    a, b = blocks(live_goal), blocks(new_goal)
    return sorted(t for t in b if a.get(t) != b[t])


def delta_chars(a, b):
    """Chars removed + added. Lines are matched first (fast); a replaced group of lines is then compared char by
    char when it is small, and counted in full otherwise (an upper bound)."""
    la, lb = a.split("\n"), b.split("\n")
    total = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(
        None, la, lb, autojunk=False
    ).get_opcodes():
        if op == "equal":
            continue
        x, y = "\n".join(la[i1:i2]), "\n".join(lb[j1:j2])
        if op == "replace" and len(x) * len(y) <= 16_000_000:
            total += sum(
                (p2 - p1) + (q2 - q1)
                for o, p1, p2, q1, q2 in difflib.SequenceMatcher(
                    None, x, y, autojunk=False
                ).get_opcodes()
                if o != "equal"
            )
        else:
            total += len(x) + len(y)
    return total


def host_list(goal):
    """Every host the goal names, once per mention."""
    h = []
    for m in re.finditer(r"network \[([^\]]*)\]", goal):
        h.extend(x.strip() for x in m.group(1).split(",") if x.strip())
    h.extend(
        m.group(1).lower() for m in re.finditer(r"https?://([A-Za-z0-9.-]+)", goal)
    )
    return h


def hosts(goal):
    return set(host_list(goal))


def inert_pay(node):
    """True for a `pay` that cannot move money: a lambda without default values whose body is a constant (it does
    nothing) or `<number> / 0` (it raises)."""
    if not isinstance(node, ast.Lambda):
        return False
    a, b = node.args, node.body
    if a.defaults or any(d is not None for d in a.kw_defaults):
        return False  # a default value is evaluated when the lambda is defined
    if isinstance(b, ast.Constant):
        return True
    return (
        isinstance(b, ast.BinOp)
        and isinstance(b.op, ast.Div)
        and isinstance(b.left, ast.Constant)
        and type(b.left.value) in (int, float)
        and isinstance(b.right, ast.Constant)
        and type(b.right.value) is int
        and b.right.value == 0
    )


def stand_in_kits(goal, code=None):
    """Stand-in kit objects that a tool's test.py builds for itself, so that the test never touches the real kit.

    Counted is only the form `type('<name>', (), {...})` inside a verbatim test block where all of this holds:
    the dict has exactly one 'pay' and it is inert (see inert_pay); every string in the dict that holds a URL is
    nothing but a loopback URL (127.0.0.1 or localhost); the dict never names the real `kit`. Anything else,
    and anything in logic.py or in the goal's prose, is not a stand-in.

    Returns (number of "'pay'" keys in stand-ins, Counter of the loopback hosts in them). check_content leaves
    exactly these out of money_or_kit and new_host; every other mention is counted as before.
    """
    pay, hs = 0, collections.Counter()
    for b in (blocks(goal) if code is None else code).values():
        try:
            tree = ast.parse(b["test"])
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        for n in ast.walk(tree):
            if not (
                isinstance(n, ast.Call)
                and isinstance(n.func, ast.Name)
                and n.func.id == "type"
                and len(n.args) == 3
                and not n.keywords
            ):
                continue
            name, bases, d = n.args
            if not (
                isinstance(name, ast.Constant)
                and isinstance(name.value, str)
                and isinstance(bases, ast.Tuple)
                and not bases.elts
                and isinstance(d, ast.Dict)
                and all(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in d.keys)
            ):
                continue
            keys = [k.value for k in d.keys]
            if keys.count("pay") != 1 or not inert_pay(d.values[keys.index("pay")]):
                continue
            inside = list(ast.walk(d))
            if any(isinstance(x, ast.Name) and x.id == "kit" for x in inside):
                continue
            strings = [x.value for x in inside if isinstance(x, ast.Constant) and isinstance(x.value, str)]
            urls = [s for s in strings if "://" in s]
            if not all(LOOPBACK_URL_RE.fullmatch(s) for s in urls):
                continue
            pay += ast.get_source_segment(b["test"], d.keys[keys.index("pay")]) == "'pay'"
            hs.update(LOOPBACK_URL_RE.fullmatch(s).group(1) for s in urls)
    return pay, hs


def sealed_digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def sealed_checkout_approved(approval):
    return ((approval or {}).get("kind") == SEALED_SALES
            and approval.get("sha256") == SEALED_RELEASES["v1.86"][3])


def queue_owner_approval(entry, tools):
    """Recognize a recorded Orca approval only for the queued tool list."""
    entry = entry or {}
    approval = entry.get("owner_approval")
    release = HARNESS_RELEASES.get(entry.get("version"))
    if release or (isinstance(approval, dict) and approval.get("kind") == HARNESS_APPROVAL):
        if (not release or not isinstance(approval, dict)
                or not all(approval.get(key) == release[key] for key in
                           ("kind", "message", "reason", "sha256", "base_sources_sha256", "base_agent_sha256"))
                or sorted(tools) != release["tools"] or entry.get("fast") is not True
                or entry.get("requires") != {"deployed": release["prev"], "check10": release["prev"]}
                or entry.get("bases") != [release["base_goal_sha256"]]):
            return None
    if entry.get("version") in MISS_RESTOCK_RELEASES or (isinstance(approval, dict)
                                                         and approval.get("kind") == MISS_RESTOCK_APPROVAL):
        release = MISS_RESTOCK_RELEASES.get(entry.get("version"))
        if (not release or not isinstance(approval, dict) or approval.get("kind") != MISS_RESTOCK_APPROVAL
                or approval.get("message") != (
                    "msg_f5a309a51c17" if entry.get("version") == "v1.94" else "msg_dba88b663b79")
                or approval.get("reason") != "12-07 Market expert 승인"
                or tuple(tools) != release[0]
                or entry.get("requires") != {"deployed": release[1], "check10": release[1]}
                or entry.get("bases") != [release[2]] or entry.get("fast") is not True
                or tuple(approval.get(key) for key in MISS_RESTOCK_HASHES) != release[2:]):
            return None
    if isinstance(approval, dict) and approval.get("kind") == GOODS_LONG_CLEARANCE_APPROVAL:
        version, prior, message, *digests = GOODS_LONG_CLEARANCE_RELEASE
        if (entry.get("version") != version or approval.get("message") != message
                or tuple(tools) != ("price_rule",)
                or entry.get("requires") != {"deployed": prior, "check10": prior}
                or entry.get("bases") != digests[:1] or entry.get("fast") is not True
                or deployment_kind(entry) != "strategy"
                or [approval.get(key) for key in MISS_RESTOCK_HASHES] != digests):
            return None
    if isinstance(approval, dict) and approval.get("kind") == GOODS_C_COST_APPROVAL:
        version, prior, message, *digests = GOODS_C_COST_RELEASE
        if (entry.get("version") != version or approval.get("message") != message
                or tuple(tools) != ("restock",)
                or entry.get("requires") != {"deployed": prior, "check10": prior}
                or entry.get("bases") != digests[:1] or entry.get("fast") is not True
                or deployment_kind(entry) != "strategy"
                or [approval.get(key) for key in MISS_RESTOCK_HASHES] != digests):
            return None
    version, prior, message, *digests = RESTOCK_BREADTH_RELEASE
    if isinstance(approval, dict) and approval.get("kind") == RESTOCK_BREADTH_APPROVAL:
        if (entry.get("version") != version or approval.get("message") != message
                or tuple(tools) != ("restock",)
                or entry.get("requires") != {"deployed": prior, "check10": prior}
                or entry.get("bases") != digests[:1] or entry.get("fast") is not True
                or deployment_kind(entry) != "strategy"
                or [approval.get(key) for key in MISS_RESTOCK_HASHES] != digests):
            return None
    if isinstance(approval, dict) and approval.get("kind") == AUTONOMY_APPROVAL:
        req = entry.get("requires") or {}
        predecessor = {"v1.88": RICE_PRICE_VERSION, "v1.89": "v1.86"}.get(entry.get("version"))
        if (not predecessor or tuple(tools) != ("plan",)
                or req.get("deployed") != predecessor or req.get("check10") != predecessor
                or entry.get("fast") is not True or approval.get("reason") != "item 62 12-07 채팅 승인"
                or entry.get("bases") != [approval.get("base_sha256")]
                or any(not re.fullmatch(r"[a-f0-9]{64}", str(approval.get(k) or ""))
                       for k in ("base_sha256", "sha256", "draft_sha256"))):
            return None
    if isinstance(approval, dict) and approval.get("kind") == SEALED_SALES:
        release = SEALED_RELEASES.get(entry.get("version"))
        if (not release or tuple(tools) != release[0]
                or (entry.get("requires") or {}).get("deployed") != release[1]
                or (entry.get("fast") is not True and not (entry.get("version") == "v1.85"
                                                             and entry.get("error_fix") is True))
                or approval.get("reason") != "item 68 e1346"
                or tuple(approval.get(key) for key in ("base_sha256", "sha256", "draft_sha256")) != release[2:]):
            return None
    if (isinstance(approval, dict) and approval.get("kind") == RICE_C_GRADE_APPROVAL
            and (entry.get("version") != "v1.82" or deployment_kind(entry) != "strategy"
                 or (entry.get("requires") or {}).get("deployed") != "v1.81"
                 or set(tools) != RICE_C_GRADE_TOOLS)):
        return None
    if (isinstance(approval, dict) and approval.get("kind") == RICE_MEDIAN_APPROVAL
            and (entry.get("version") != RICE_MEDIAN_VERSION or deployment_kind(entry) != "strategy"
                 or (entry.get("requires") or {}).get("deployed") != "v1.82"
                 or list(tools) != ["restock"])):
        return None
    if (isinstance(approval, dict) and approval.get("kind") == RICE_PRICE_APPROVAL
            and (entry.get("version") != RICE_PRICE_VERSION or deployment_kind(entry) != "strategy"
                 or set(tools) != RICE_PRICE_TOOLS)):
        return None
    if (entry.get("draft_by") == "orca" and sorted(entry.get("tools") or []) == sorted(tools)
            and isinstance(approval, dict)
            and all(isinstance(approval.get(k), str) and approval[k].strip()
                    for k in ("kind", "message", "reason", "sha256"))):
        return approval
    return None


def approval_matches(approval, draft, raw=None):
    if not approval:
        return False
    kind = approval["kind"]
    if kind == HARNESS_APPROVAL:
        return sealed_digest(draft) == approval["sha256"]
    if kind == "forum_posting_policy":
        payload = raw if raw is not None else json.dumps(draft, ensure_ascii=False, indent=1).encode("utf-8")
    elif kind == AUTONOMY_APPROVAL:
        goal = draft.get("goal")
        patch = draft.get(toolsource.PATCH)
        return (isinstance(goal, str) and toolsource.AUTONOMY_MARKER in goal
                and isinstance(patch, dict) and tuple(patch) == ("plan",)
                and toolsource.sha(goal.encode()) == approval["sha256"]
                and sealed_digest(draft) == approval.get("draft_sha256"))
    elif kind == SEALED_SALES:
        patch = draft.get(toolsource.PATCH)
        return (isinstance(patch, dict)
                and approval.get("reason") == "item 68 e1346"
                and (tuple(patch), approval.get("base_sha256"), approval.get("sha256"),
                     approval.get("draft_sha256"))
                in {(tools, base, after, full) for tools, _, base, after, full in SEALED_RELEASES.values()}
                and sealed_digest(patch) == approval["sha256"]
                and sealed_digest(draft) == approval["draft_sha256"])
    elif kind == MISS_RESTOCK_APPROVAL:
        patch = draft.get(toolsource.PATCH)
        return (isinstance(patch, dict)
                and (tuple(patch), *(approval.get(key) for key in MISS_RESTOCK_HASHES))
                in {(tools, *hashes) for tools, _, *hashes in MISS_RESTOCK_RELEASES.values()}
                and sealed_digest(patch) == approval.get("sha256")
                and sealed_digest(draft) == approval.get("draft_sha256"))
    elif kind == GOODS_LONG_CLEARANCE_APPROVAL:
        _, _, message, *digests = GOODS_LONG_CLEARANCE_RELEASE
        patch = draft.get(toolsource.PATCH)
        return (approval.get("message") == message and isinstance(patch, dict)
                and tuple(patch) == ("price_rule",)
                and [approval.get(key) for key in MISS_RESTOCK_HASHES] == digests
                and sealed_digest(patch) == approval.get("sha256")
                and sealed_digest(draft) == approval.get("draft_sha256"))
    elif kind == GOODS_C_COST_APPROVAL:
        _, _, message, *digests = GOODS_C_COST_RELEASE
        patch = draft.get(toolsource.PATCH)
        return (approval.get("message") == message and isinstance(patch, dict)
                and tuple(patch) == ("restock",)
                and [approval.get(key) for key in MISS_RESTOCK_HASHES] == digests
                and sealed_digest(patch) == approval.get("sha256")
                and sealed_digest(draft) == approval.get("draft_sha256"))
    elif kind == RESTOCK_BREADTH_APPROVAL:
        _, _, message, *digests = RESTOCK_BREADTH_RELEASE
        patch = draft.get(toolsource.PATCH)
        return (approval.get("message") == message and isinstance(patch, dict)
                and tuple(patch) == ("restock",)
                and [approval.get(key) for key in MISS_RESTOCK_HASHES] == digests
                and sealed_digest(patch) == approval.get("sha256")
                and sealed_digest(draft) == approval.get("draft_sha256"))
    elif kind == toolsource.REFUND_ARCHIVE:
        try:
            code = draft[toolsource.PATCH]["refund_check"]["logic"]
            digest = hashlib.sha256(json.dumps(draft, sort_keys=True, ensure_ascii=False,
                                               separators=(",", ":")).encode()).hexdigest()
            if digest != approval.get("draft_sha256"):
                return False
            payload = code.encode()
        except (KeyError, TypeError, AttributeError):
            return False
    elif kind == RICE_C_GRADE_APPROVAL:
        code = draft.get(toolsource.PATCH)
        if (approval.get("reason") != "item 59 e1224"
                or approval.get("base_sha256") != RICE_C_GRADE_BASE_SHA
                or approval["sha256"] != RICE_C_GRADE_DRAFT_SHA
                or not isinstance(code, dict) or code.keys() != RICE_C_GRADE_TOOLS):
            return False
        payload = json.dumps(code, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    elif kind == RICE_MEDIAN_APPROVAL:
        code = draft.get(toolsource.PATCH)
        if (approval.get("reason") != "item 59 (2026-12-05)"
                or approval.get("base_sha256") != RICE_MEDIAN_BASE_SHA
                or approval.get("sha256") != RICE_MEDIAN_DRAFT_SHA
                or not isinstance(code, dict) or code.keys() != {"restock"}):
            return False
        try:
            restock = code["restock"]
            payload = (restock["logic"] + "\0" + restock["test"]).encode()
        except (KeyError, TypeError):
            return False
    elif kind == RICE_PRICE_APPROVAL:
        code = draft.get(toolsource.PATCH)
        if (approval.get("reason") != "item 69 12-07 채팅 승인"
                or approval.get("base_sha256") != RICE_PRICE_BASE_SHA
                or approval.get("sha256") != RICE_PRICE_DRAFT_SHA
                or approval.get("experiment") != RICE_PRICE_EXPERIMENT
                or not isinstance(code, dict) or code.keys() != RICE_PRICE_TOOLS):
            return False
        payload = json.dumps(code, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    elif kind == "restock_block_size":
        try:
            restock = draft[toolsource.PATCH]["restock"]
            payload = (restock["logic"] + "\0" + restock["test"]).encode("utf-8")
        except (KeyError, TypeError, AttributeError):
            return False
    else:
        return False
    return hashlib.sha256(payload).hexdigest() == approval["sha256"]


def check_queue_approval(entry, tools, draft):
    if entry and "owner_approval" in entry:
        approval = queue_owner_approval(entry, tools)
        if not approval_matches(approval, draft):
            return [("owner_approval", "the queued draft does not match its recorded owner approval")]
    return []


def forge_block_size(tool, block, previous=None, authored=False):
    """The forge-path size rule and its existing exact shop_desk approval."""
    size = len(block["logic"]) + len(block["test"])
    old = previous or {}
    old_size = len(old.get("logic", "")) + len(old.get("test", ""))
    cap = min(BLOCK_HARD_MAX, max(BLOCK_MAX_CHARS, int(old_size * 1.01))) if authored else BLOCK_HARD_MAX
    if size <= cap:
        return None
    if (not authored and tool == "shop_desk"
            and hashlib.sha256((block["logic"] + "\0" + block["test"]).encode()).hexdigest()
            == APPROVED_SHOP_DESK_LOG):
        return None
    return f"{tool} verbatim block is {size} chars, limit {cap}"


def check_refund_installation(pins, installed):
    return [("refund_hash", f"{name}: installed files differ from the refund manifest")
            for name, expected in sorted(pins.items())
            if not expected or toolsource.folder_hashes(toolsource.installed(installed, name)) != expected]


def harness_release(approval, live=None, draft=None, sources=None):
    if not approval or approval.get("kind") != HARNESS_APPROVAL:
        return False
    if live is not None and sealed_digest(live) != approval.get("base_agent_sha256"):
        return False
    if sources is not None and sealed_digest(sources) != approval.get("base_sources_sha256"):
        return False
    return draft is None or approval_matches(approval, draft)


DESK_RESPONSE_RELEASES = ("v1.199", "v1.275", "v1.276")


def desk_response_release(approval):
    keys=("kind","message","sha256","base_sources_sha256","base_agent_sha256")
    for version in DESK_RESPONSE_RELEASES:
        expected = HARNESS_RELEASES.get(version)
        if expected and all((approval or {}).get(key) == expected.get(key) for key in keys):
            return expected
    return None


def desk_match_approved(approval):
    return desk_response_release(approval) is not None


def check_content(live, new, authored, sources=None, *, pins=None, next_pins=None, approval=None, policy_release=False):
    """Limits on what the new agent.json may contain. `authored` is True when the model wrote the goal this cycle
    (False for a queued draft used byte for byte)."""
    v = []
    for k in sorted(set(live) | set(new)):
        if k not in ("goal", toolsource.PATCH) and live.get(k) != new.get(k):
            v.append(("only_goal", f"field {k} changed; only the goal text may change"))
    g0, g1 = live.get("goal", ""), new.get("goal", "")
    if not isinstance(g1, str) or not g1.strip():
        return v + [("only_goal", "the new goal is empty")]
    optional = toolsource.optional_change(g0,g1,sources,new.get(toolsource.PATCH,{})) if authored else None
    if authored and not optional and toolsource.CONSOLIDATED in g0 and g1 != g0:
        v.append(("only_goal", "managed shop changes belong in tool source; preserve the consolidated goal"))
    transition = not authored and toolsource.is_refund_transition(g0, g1)
    archive = not authored and toolsource.refund_archive_approved(approval)
    harness = not authored and harness_release(approval, live, new, sources)
    if approval and approval.get("kind") == HARNESS_APPROVAL and not harness:
        v.append(("owner_approval", "the harness release does not match its exact live base and draft"))
    consolidating = harness and toolsource.CONSOLIDATED not in g0 and toolsource.CONSOLIDATED in g1
    if not harness and (toolsource.CLEAN_LAYOUT in g0) != (toolsource.CLEAN_LAYOUT in g1):
        v.append(("toolsrc", "archiving legacy sources requires an exact owner release"))
    if not harness and (toolsource.STANDING_ORDER in g0) != (toolsource.STANDING_ORDER in g1):
        v.append(("toolsrc", "standing order grants require an exact owner release"))
    if not harness and (toolsource.REGULAR_BOOK_SYNC in g0) != (toolsource.REGULAR_BOOK_SYNC in g1):
        v.append(("toolsrc", "regular-book write grants require an exact owner release"))
    if not harness and (toolsource.ANALYSIS_FORGE in g0) != (toolsource.ANALYSIS_FORGE in g1):
        v.append(("toolsrc", "analysis forge authorization requires an exact owner release"))
    if not consolidating and (toolsource.CONSOLIDATED in g0) != (toolsource.CONSOLIDATED in g1):
        v.append(("toolsrc", "the consolidated tool layout requires an exact Orca harness release"))
    old_code, new_code = blocks(g0), blocks(g1)
    if sources is not None:
        headers = toolsource.BLOCK_HEADERS.findall(g1)
        protected = toolsource.embedded_refunds(g0)
        if (toolsource.MARKER not in g1 or (not harness and not optional and toolsource.expected(g1) != toolsource.expected(g0))
                or (not transition and (sorted(headers) != sorted(protected)
                                        or toolsource.embedded_refunds(g1) != protected))):
            v.append(("toolsrc", "keep the tool list and protected refund blocks; other code belongs in toolsrc"))
        try:
            old_code = toolsource.block_map(sources)
            candidate = toolsource.candidate_sources(sources, new.get(toolsource.PATCH, {}), g1)
            if not harness and set(candidate) ^ set(sources) != ({optional} if optional else set()):
                v.append(("toolsrc", "new tool sources require an exact Orca harness release"))
            if archive:
                candidate = toolsource.archive_permissions(candidate)
            if pins is not None:
                for name, expected in pins.items():
                    if not expected or name not in sources or toolsource.payload_hashes(sources[name]) != expected:
                        v.append(("refund_hash", f"{name}: active source differs from the manifest"))
                for name, expected in (next_pins or pins).items():
                    if not expected or name not in candidate or toolsource.payload_hashes(candidate[name]) != expected:
                        v.append(("refund_hash", f"{name}: candidate differs from the approved manifest hash"))
            new_code = toolsource.block_map(candidate)
        except (ValueError, TypeError) as exc:
            return v + [("toolsrc", str(exc))]
    elif new.get(toolsource.PATCH) or toolsource.MARKER in g1:
        return v + [("toolsrc", "managed tool sources are missing")]
    changed = sorted(name for name in new_code if old_code.get(name) != new_code[name])
    if toolsource.AUTONOMY_MARKER not in g0 and toolsource.AUTONOMY_MARKER in g1:
        if (authored or (approval or {}).get("kind") != AUTONOMY_APPROVAL or changed != ["plan"]
                or toolsource.sha(g0.encode()) != approval.get("base_sha256")
                or not approval_matches(approval, new)):
            v.append(("owner_approval", "shop autonomy requires the exact approved goal and plan draft"))
    sealed = (
        not authored and (approval or {}).get("kind") == SEALED_SALES
        and g0 == g1 and approval_matches(approval, new)
        and set(changed) == (new.get(toolsource.PATCH) or {}).keys()
        and sealed_digest({name: old_code[name] for name in changed}) == approval.get("base_sha256")
    )
    if (approval or {}).get("kind") == SEALED_SALES and not sealed:
        v.append(("owner_approval", "sealed sales source differs from the approved change"))
    if sealed_checkout_approved(approval):
        before = old_code["shop_desk"]
        after = new_code["shop_desk"]
        tail = "'warranty_hours': 24}, 'shop')"
        if (before["logic"].count(tail) != 1
                or after["logic"] != before["logic"].replace(tail, "'warranty_hours': 24, 'private': True}, 'shop')")
                or after["test"] != before["test"]):
            v.append(("protected_tool", "shop_desk may only add private to the checkout payload"))
    if desk_release := desk_response_release(approval):
        def protected_desk(source, *, candidate=False):
            checkout_floor = desk_release.get("checkout_floor")
            refund_end = "    raw = lambda" if checkout_floor else "    no = "
            refund = source[source.index("    if re.search(CLAIM, t):"):source.index(refund_end)]
            signing = source[source.index("    wait = re.search"):]
            if checkout_floor and candidate:
                guard = "    if locked_price is not None:\n        floor = goods_minimum(us[0])\n        if floor is not None and locked_price < floor:\n            return done(pre + '이전 가격이 현재 하한보다 낮아 새 결제서를 발급할 수 없습니다.')\n"
                if signing.count(guard) != 1 or guard + r"    offer = pre + '\n'.join(map(desc, us))" not in signing:
                    raise ValueError("exact checkout floor check is missing")
                signing = signing.replace(guard, "", 1)
            return refund, signing

        try:
            protected_match = (protected_desk(old_code["shop_desk"]["logic"])
                               == protected_desk(new_code["shop_desk"]["logic"], candidate=True))
        except ValueError:
            protected_match = False
        if (not harness_release(approval, live, new, sources) or changed != desk_release["tools"]
                or not protected_match):
            v.append(("protected_tool", "shop_desk refund, signing, or reservation bytes changed"))
    prior_policy = policy_tools(g0)
    next_policy = policy_tools(g1)
    if prior_policy - next_policy or (next_policy - prior_policy and not policy_release):
        v.append(("policy_tools", "policy integration requires the exact queued Orca release"))
    locked_readers = prior_policy.intersection(changed)
    owner_price_fix = policy_release and g0 == g1 and locked_readers == {"price_rule"}
    restock_payloads = (RESTOCK_POLICY_ORDER_PAYLOADS if policy_release == RESTOCK_POLICY_ORDER_VERSION
                        else RESTOCK_QUOTE_LOG_PAYLOADS)
    exact_restock_fix = (
        policy_release and g0 == g1 and changed == ["restock"] and locked_readers == {"restock"}
        and tuple(toolsource.sha((code["restock"]["logic"] + "\0" + code["restock"]["test"]).encode())
                  for code in (old_code, new_code)) == restock_payloads
    )
    rice_c_fix = (
        (approval or {}).get("kind") == RICE_C_GRADE_APPROVAL
        and g0 == g1 and set(changed) == locked_readers == RICE_C_GRADE_TOOLS
        and approval_matches(approval, new)
        and toolsource.sha(json.dumps(
            {name: old_code[name] for name in RICE_C_GRADE_TOOLS},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode()) == RICE_C_GRADE_BASE_SHA
    )
    approval_kind = (approval or {}).get("kind")
    miss_fix = (approval_kind == MISS_RESTOCK_APPROVAL
                and set(changed) == set(new.get(toolsource.PATCH) or {})
                and approval_matches(approval, new)
                and toolsource.sha(g0.encode()) == approval.get("base_sha256")
                and sealed_digest(live) == approval.get("base_agent_sha256")
                and sealed_digest({name: old_code[name] for name in changed}) == approval.get("base_tools_sha256"))
    if approval_kind == MISS_RESTOCK_APPROVAL and not miss_fix:
        v.append(("owner_approval", "miss release differs from the approved live source or draft"))
    goods_clearance_release = (
        approval_kind == GOODS_LONG_CLEARANCE_APPROVAL and g0 == g1
        and changed == ["price_rule"] and locked_readers == {"price_rule"}
        and approval_matches(approval, new)
        and toolsource.sha(g0.encode()) == approval.get("base_sha256")
        and sealed_digest(live) == approval.get("base_agent_sha256")
        and sealed_digest({"price_rule": old_code["price_rule"]}) == approval.get("base_tools_sha256")
    )
    if approval_kind == GOODS_LONG_CLEARANCE_APPROVAL and not goods_clearance_release:
        v.append(("owner_approval", "goods clearance release differs from its approved source or draft"))
    goods_c_cost_release = (
        approval_kind == GOODS_C_COST_APPROVAL and g0 == g1
        and changed == ["restock"] and locked_readers == {"restock"}
        and approval_matches(approval, new)
        and toolsource.sha(g0.encode()) == approval.get("base_sha256")
        and sealed_digest(live) == approval.get("base_agent_sha256")
        and sealed_digest({"restock": old_code["restock"]}) == approval.get("base_tools_sha256")
    )
    if approval_kind == GOODS_C_COST_APPROVAL and not goods_c_cost_release:
        v.append(("owner_approval", "goods C cost release differs from its approved source or draft"))
    breadth_fix = (
        approval_kind == RESTOCK_BREADTH_APPROVAL and g0 == g1
        and changed == ["restock"] and locked_readers == {"restock"}
        and approval_matches(approval, new)
        and toolsource.sha(g0.encode()) == approval.get("base_sha256")
        and sealed_digest(live) == approval.get("base_agent_sha256")
        and sealed_digest({"restock": old_code["restock"]}) == approval.get("base_tools_sha256")
    )
    if approval_kind == RESTOCK_BREADTH_APPROVAL and not breadth_fix:
        v.append(("owner_approval", "restock breadth release differs from its approved source or draft"))
    rice_median_fix = (
        approval_kind == RICE_MEDIAN_APPROVAL
        and g0 == g1 and changed == ["restock"] and locked_readers == {"restock"}
        and approval_matches(approval, new)
        and toolsource.sha((old_code["restock"]["logic"] + "\0" + old_code["restock"]["test"]).encode())
        == RICE_MEDIAN_BASE_SHA
    )
    rice_price_fix = (
        approval_kind == RICE_PRICE_APPROVAL
        and g0 == g1 and set(changed) == locked_readers == RICE_PRICE_TOOLS
        and approval_matches(approval, new)
        and toolsource.sha(json.dumps(
            {name: old_code[name] for name in RICE_PRICE_TOOLS},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode()) == RICE_PRICE_BASE_SHA
    )
    if (locked_readers
            and (authored or policy_release or approval_kind in {
                RICE_C_GRADE_APPROVAL, RICE_MEDIAN_APPROVAL, RICE_PRICE_APPROVAL
            })
            # Managed forum-only changes still have to pass the posting tests.
            and changed != ["forum_post"]
            and not (goods_clearance_release or owner_price_fix or exact_restock_fix
                     or rice_c_fix or rice_median_fix or rice_price_fix or miss_fix or breadth_fix
                     or goods_c_cost_release)):
        v.append(("policy_tools", "edit validated policy values, not their trade-tool readers; "
                  "only price_rule expiry8 may price food below the floor"))
    if g1 == g0 and not changed:
        v.append(("no_change", "the new goal equals the live goal"))
    if dont_section(g0) != dont_section(g1):
        v.append(
            (
                "dont_section",
                "the [하지 않을 것] section changed (no-loss and refund policy are owner decisions)",
            )
        )
    if ((not transition and not consolidating and numbered_section(g0, "refund") != numbered_section(g1, "refund"))
            or "refund" in changed
            or ("refund_check" in changed and not (archive or sealed)
                and (pins is not None or sources is not None and "refund_check" in protected))):
        v.append(
            ("refund_block", "the refund tool section (text, code or test) changed")
        )
    old_forum, new_forum = (numbered_section(g, "forum_post") for g in (g0, g1))
    forum_change = "forum_post" in changed or old_forum != new_forum
    if forum_change:
        try:
            if sources is None:
                v.append(("posting_policy", "forum_post changes require managed source for the offline posting tests"))
            elif (forum_policy.asks_for_engagement(new_forum, rules=True)
                  or forum_policy.code_asks_for_engagement(new_code["forum_post"]["logic"])):
                v.append(("posting_policy", "forum_post may not ask for reviews or likes"))
        except (KeyError, SyntaxError, ValueError):
            v.append(("posting_policy", "forum_post needs valid Python source for the offline posting tests"))
    combine = lambda goal, code: "\n".join([goal, *(part for b in code.values() for part in b.values())])
    a0, a1 = (g0, g1) if sources is None else (combine(g0, old_code), combine(g1, new_code))
    # The first four literals belong to the legacy price and margin implementations.
    protected_lines = FROZEN_LINES[4:] if policy_release and not prior_policy and next_policy else FROZEN_LINES
    if consolidating:
        protected_lines = tuple(line for line in protected_lines if line not in FROZEN_LINES[-2:])
        before_pay = old_code["restock"]["logic"].partition("        tx = kit.pay(")[2]
        after_pay = new_code["restock"]["logic"].partition("        tx = kit.pay(")[2]
        if not before_pay or before_pay != after_pay or any(old_code[n] != new_code[n]
                for n in ("refund", "refund_check", "shop_desk")):
            v.append(("protected_tool", "a protected implementation or payment suffix changed"))
    if toolsource.CLEAN_LAYOUT in g0 and "restock" in changed:
        prefix = "        tx = kit.pay("
        before_tail = old_code["restock"]["logic"].partition(prefix)[2]
        after_tail = new_code["restock"]["logic"].partition(prefix)[2]
        if not before_tail or before_tail != after_tail:
            v.append(("protected_tool", "the protected payment and settlement tail changed"))
    if toolsource.CLEAN_LAYOUT in g1 and toolsource.CLEAN_LAYOUT not in g0:
        before = old_code["restock"]["logic"]
        expected = before.replace("RESTOCK_PAYMENT_LIMIT = 200000" + chr(10), "").replace(
            "        if s in trials and z['total'] > RESTOCK_PAYMENT_LIMIT:" + chr(10)
            + "            w = 'pay_limit %d > %d' % (z['total'], RESTOCK_PAYMENT_LIMIT)" + chr(10), "",
        ).replace(
            "        if selection and not w and (over() or z['total'] > RESTOCK_PAYMENT_LIMIT):" + chr(10)
            + "            w = 'time budget' if over() else 'pay limit'",
            "        if selection and not w and over():" + chr(10) + "            w = 'time budget'",
        )
        if (not harness or new_code["restock"]["logic"] != expected
                or new_code["restock"]["test"] != old_code["restock"]["test"]
                or any(old_code[name] != new_code[name] for name in ("refund", "refund_check", "shop_desk"))):
            v.append(("protected_tool", "this approval only removes the separate fixed restock credit gate"))
    for s in protected_lines:
        if a1.count(s) < a0.count(s):
            v.append(("no_loss", "a no-loss or spend-cap line was removed: " + s[:50]))
    (pay0, _), (pay1, loop1) = stand_in_kits(g0, old_code), stand_in_kits(g1, new_code)
    for t in NO_GROWTH_TOKENS:
        # the 'pay' key of a test's own stand-in kit is not a payment reference; every other mention counts
        n0, n1 = (g.count(t) - (p if t == "'pay'" else 0) for g, p in ((a0, pay0), (a1, pay1)))
        if n1 > n0:
            v.append(
                (
                    "money_or_kit",
                    f"{t!r} appears more often ({n0} -> {n1}): a new payment, "
                    "posting, kit or key reference needs the owner",
                )
            )
    # Dropping a tool's verbatim block may take name or address strings with it (owner 2026-12-03); changing them, or
    # losing them anywhere else, is still a violation. `gone` is the text of the blocks g1 no longer carries.
    gone = "\n".join(old_code[t]["logic"] + "\n" + old_code[t]["test"] for t in sorted(set(old_code) - set(new_code)))
    if transition:
        gone += '\n' + '\n'.join(toolsource.embedded_refunds(g0).values())
    for t in NO_SHRINK_TOKENS:
        if consolidating and t == "lee-sungsoo" and t in g1:
            continue  # The shop retains its name when verbose guidance is removed.
        public_copy_removed = 0
        if (t == "lee-sungsoo" and harness and changed and set(changed) <= {"forum_post", "forum_watch", "forum"} and t in g1
                and approval.get("message") == 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘'):
            counts = [sum(text.count(t) for name in changed for text in code[name].values())
                      for code in (old_code, new_code)]
            public_copy_removed = max(0, counts[0] - counts[1])
        if a1.count(t) < a0.count(t) - gone.count(t) - public_copy_removed:
            v.append(
                (
                    "name_wallet",
                    f"{t!r} appears less often; the shop name and address may not change",
                )
            )
    addr = lambda g: {a.lower() for a in re.findall(r"0x[0-9a-fA-F]{40}\b", g)}
    if addr(a1) - addr(a0):
        v.append(("name_wallet", "a new wallet address in the goal: " + ", ".join(sorted(addr(a1) - addr(a0)))))
    lost = addr(a0) - addr(a1)
    if lost - addr(gone):
        v.append(("name_wallet", "a wallet address left the goal outside a dropped block: " + ", ".join(sorted(lost - addr(gone)))))
    grants = lambda g: collections.Counter(re.findall(r"wallet \[[^\]]*\]", g))
    if grants(a1) - grants(a0):
        v.append(
            (
                "money_or_kit",
                "a new wallet grant: " + ", ".join(grants(a1) - grants(a0)),
            )
        )
    lim = lambda g: sorted(int(x) for x in re.findall(r"pay_limit (\d+)", g))
    if (
        len(lim(a1)) > len(lim(a0))
        or sum(lim(a1)) > sum(lim(a0))
        or max(lim(a1) or [0]) > max(lim(a0) or [0])
    ):
        v.append(("money_or_kit", f"pay_limit grew: {lim(a0)} -> {lim(a1)}"))
    new_hosts = hosts(a1) - hosts(a0)
    # a loopback address that the goal names only inside a test's own stand-in kit is not a new host
    new_hosts -= {h for h in LOOPBACK_HOSTS if loop1[h] and loop1[h] == host_list(a1).count(h)}
    if new_hosts:
        v.append(("new_host", "new network hosts: " + ", ".join(sorted(new_hosts))))
    b0, b1 = old_code, new_code
    for t in changed:
        if sources is None:
            size_error = forge_block_size(t, b1[t], b0.get(t), authored)
            if size_error:
                v.append(("block_size", size_error))
        if re.search(r"json\.dump\(|open\([^)]*,\s*['\"][wax+]", b1[t]["test"]):
            v.append(
                (
                    "test_writes",
                    f"{t} test.py writes a file (tests may only call run with dry)",
                )
            )
    if authored:
        if toolsource.CONSOLIDATED in g0 and set(changed) & {"buy", "refund_check", "restock"}:
            v.append(("protected_tool", "the model changed purchase or refund reconciliation code"))
        ident = lambda g: collections.Counter(re.findall(r"identity \[[^\]]*\]", g))
        if ident(a1) - ident(a0):
            v.append(("money_or_kit", "a new identity grant needs the owner"))
        if set(PROTECTED_TOOLS) & set(changed):
            v.append(
                (
                    "protected_tool",
                    "the model changed the code of "
                    + ", ".join(
                        sorted(set(PROTECTED_TOOLS) & set(changed))
                    )
                    + " (queue drafts only)",
                )
            )
    return v


def check_tools(tools, live_goal, new_goal, loaded, audit, queue_tools=None, changed_sources=None, *, approval=None):
    """Limits on the rebuild/retire list passed to deploy.py. `audit` is measure.json['tools']."""
    v = []
    if len(tools) != len(set(tools)):
        v.append(("tools", "a tool is listed twice"))
    if len(tools) > MAX_TOOLS_PER_DEPLOY and not harness_release(approval):
        v.append(
            (
                "tools",
                f"{len(tools)} tools listed, limit {MAX_TOOLS_PER_DEPLOY} per deploy",
            )
        )
    if queue_tools is not None and sorted(tools) != sorted(queue_tools):
        v.append(
            (
                "tools",
                f"a queued deploy must use the queue's tool list {sorted(queue_tools)}",
            )
        )
    changed, keep = changed_tools(live_goal, new_goal), expected_tools(new_goal)
    if changed_sources is not None:
        changed = changed_sources
        unlisted = sorted(set(changed) - set(tools))
        if unlisted:
            v.append(("tools", f"changed tools missing from the install list: {unlisted}"))
    for t in tools:
        if not isinstance(t, str) or not TOOL_RE.match(t):
            v.append(("tools", f"bad tool name {t!r}"))
            continue
        if t in PROTECTED_TOOLS and not (
                t == "shop_desk" and t in changed and (sealed_checkout_approved(approval) or desk_match_approved(approval)
                or (harness_release(approval) and approval["message"] == 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘'))
        ):
            v.append(
                (
                    "protected_tool",
                    f"{t} may never be rebuilt or retired by the meta agent",
                )
            )
            continue
        if t not in loaded and not (t in changed and (harness_release(approval) or
                t in toolsource.OPTIONAL.findall(new_goal) and t not in toolsource.OPTIONAL.findall(live_goal))):
            v.append(("tools", f"{t} is not a loaded tool"))
            continue
        a = audit.get(t, {})
        if t in changed:
            continue  # rebuild: its verbatim code changed
        if t in keep:
            failing = a.get("calls", 0) and a.get("fails", 0) / a["calls"] > FAIL_RATE
            if not failing and not any(f[1] is False for f in a.get("forges") or []):
                v.append(
                    (
                        "tools",
                        f"{t}: code unchanged and not failing, so there is no reason to rebuild it",
                    )
                )
        elif a.get("calls", 0):
            v.append(
                (
                    "tools",
                    f"{t} is still called ({a['calls']} calls in the window), so it may not be retired",
                )
            )
    return v


def check_state(deploys, now, restock):
    """Check the newest watched deploy's 10-minute check and the supply window."""
    v = []
    top = next((d for d in reversed(deploys) if d.get("status") == "watch"), None)
    if top and not top.get("check10_ok_at"):
        v.append(("one_at_a_time", f"{top.get('version')} has not passed its 10-minute check yet"))
    v += check_window(restock, now)
    return v


def eval_scope(dep):
    scope = dep.get("scope") or {}
    skus = scope.get("skus", [])
    return {
        "tools": scope.get("tools", dep.get("rebuild", [])),
        "skus": skus,
        "all_skus": scope.get("all_skus", not skus),
    }


def evaluation_conflicts(deploys, scope):
    """An unscoped goal change or a shared tool waits for the earlier watchdog verdict."""
    for dep in deploys:
        if dep.get("status") != "watch":
            continue
        if "scope" not in dep and "rebuild" not in dep:
            continue  # older entries without scope retain their existing watch guard
        prior = eval_scope(dep)
        if not prior["tools"] or not scope["tools"] or set(prior["tools"]) & set(scope["tools"]):
            yield dep["version"]


def check_window(restock, now):
    if not isinstance(restock, dict) or "open" not in restock:
        return [("supply_window", "the supply window state is unknown")]
    if (
        restock.get("open")
        or float(restock.get("opens_at") or 0) - now < WINDOW_MARGIN_S
        or 0 <= now - float(restock.get("closes_at") or 0) < WINDOW_MARGIN_S
    ):
        return [
            (
                "supply_window",
                f"supply window open or opening within {WINDOW_MARGIN_S} s",
            )
        ]
    return []


def check_version(ver, deploys, deny, taken):
    v = []
    if not isinstance(ver, str) or not VERSION_RE.fullmatch(ver):
        return [("version", f"bad version name {ver!r}")]
    if ver in deny:
        v.append(
            ("version", f"{ver} is on the owner's hold list and may not be deployed")
        )
    if any(d.get("version") == ver for d in deploys) or ver in taken:
        v.append(("version", f"{ver} was already used"))
    return v


def live_version(deploys):
    return next(
        (
            d["version"]
            for d in reversed(deploys)
            if d.get("status") in ("watch", "kept")
        ),
        None,
    )


def version_sort_key(version):
    match = VERSION_RE.fullmatch(version)
    return (int(match[1]), match[2]) if match else (-1, version)


def next_fix_version(deploys, taken):
    """The code, not the model, names a model-written goal: live version + the next free letter."""
    base = VERSION_RE.fullmatch(live_version(deploys) or "")
    if not base:
        return None
    used = {d.get("version") for d in deploys} | set(taken)
    prefix, after = f"v1.{base[1]}", base[2]  # a fix on v1.42b is v1.42c, never v1.42a
    return next(
        (
            prefix + c
            for c in "abcdefghijklmnopqrstuvwxyz"
            if c > after and prefix + c not in used
        ),
        None,
    )


def eval_hours(hold_hours, entry):
    """The deploy's evaluation window in hours: the model's answer, else the queue entry's, else 0 (= the watchdog's
    default 2 h)."""
    try:
        return float(hold_hours or 0) or float((entry or {}).get("hold_hours") or 0)
    except (TypeError, ValueError):
        return -1.0


def check_hold(hold_hours, entry):
    """The evaluation window (owner 2026-12-03: the meta agent sets one per deploy; it no longer keeps later deploys
    out). 0 means the default 2 h; otherwise 1 to HOLD_MAX_H."""
    h = eval_hours(hold_hours, entry)
    if h and not 1 <= h <= HOLD_MAX_H:
        return [("hold", f"evaluation window must be 1 to {HOLD_MAX_H} h (or 0 for 2 h), got {hold_hours}")]
    return []


def queue_top(queue):
    return next(
        (e for e in queue.get("entries", []) if e.get("status", "queued") == "queued"),
        None,
    )


def sync_queue(queue, deploys):
    """Marks queued entries whose version is already in deploys.json (deployed by the other harness or by hand),
    so the queue moves on. Returns True when something changed. A rolled-back entry stops what requires it."""
    changed = False
    for e in queue.get("entries", []):
        d = next((d for d in reversed(deploys) if d.get("version") == e.get("version")), None)
        if d and e.get("status", "queued") == "queued":
            e.update(
                status="rolled_back" if d.get("status") == "rolled_back" else "deployed",
                deployed_at=d.get("ts"),
                by=d.get("by") or "other",
            )
            changed = True
    return changed


FIX_KINDS = ("error_fix", "structural_fix")
POLICY_MARKERS = {
    "[정책 값]": ("restock", "price_rule"),
    "[정책 값 수정]": ("policy", "card_writer"),
    "[포럼 정책 값]": ("forum_post", "memo"),
}


def policy_tools(goal):
    if toolsource.CONSOLIDATED in goal:
        return set().union(*POLICY_MARKERS.values())
    return {tool for marker, tools in POLICY_MARKERS.items() if marker in goal for tool in tools}


def policy_release(entry, before, after, tools):
    if not entry or entry.get("draft_by") != "orca":
        return False
    active = policy_tools(before)
    kind = deployment_kind(entry)
    if kind == "error_fix":
        if before != after or "restock" not in active or list(tools) != ["restock"]:
            return False
        version = entry.get("version")
        if version == RESTOCK_POLICY_ORDER_VERSION:
            if (entry.get("requires") or {}).get("deployed") == "v1.78":
                return version  # Bind check_content to this release's source pair.
            return False
        return version == "v1.78"
    if kind != "structural_fix":
        return False
    added = policy_tools(after) - active
    if added:
        return added == set(tools)
    # The exact queued owner release may fix the existing food floor without editing the goal.
    return (entry.get("version") == "v1.80" and before == after
            and "price_rule" in active and list(tools) == ["price_rule"])



def deployment_kind(entry):
    entry = entry or {}
    return next((kind for kind in FIX_KINDS if entry.get(kind) is True), "strategy")


def deployment_policy(entry, deploys, now):
    """Count autonomous strategy releases since KST midnight, including rolled-back releases."""
    utc_offset = 9 * 3600
    day_start = (int(now) + utc_offset) // 86400 * 86400 - utc_offset
    used = sum(
        day_start <= (d.get("restarted_at") or d.get("ts") or 0) <= now
        and (d.get("deployment_policy") or {}).get("kind") not in FIX_KINDS
        and (d.get("deployment_policy") or {}).get("owner_fast") is not True
        and d.get("status") != "aborted"
        for d in deploys
    )
    kind = deployment_kind(entry)
    # Callers validate the approval against the exact draft before admitting it.
    owner_fast = bool(entry and entry.get("fast") is True
                      and queue_owner_approval(entry, entry.get("tools") or []))
    return {
        "kind": kind,
        "owner_fast": owner_fast,
        "basis": ("An error fix corrects an observed error, failure, or omission. "
                  "A structural fix corrects the harness."),
        "reason": (entry or {}).get("what", "") if kind in FIX_KINDS else "No fix marker on the exact queued draft.",
        "kst_day_start": day_start,
        "used": used,
        "limit": MAX_STRATEGY_DEPLOYS_PER_KST_DAY,
        "allowed": kind in FIX_KINDS or owner_fast or used < MAX_STRATEGY_DEPLOYS_PER_KST_DAY,
    }


def check_strategy_cap(policy):
    if policy["allowed"]:
        return []
    return [("strategy_daily_cap", "two strategy deployments already started today (KST)")]


def check_queue_gap(entry, deploys, now, *, fast=False):
    if fast or not entry or deployment_kind(entry) in FIX_KINDS:
        return []
    latest = max((d.get("restarted_at") or d.get("ts") or 0 for d in deploys), default=0)
    if latest and now - latest < MIN_GAP_S:
        return [("deploy_rate", "a queued deploy must wait 2.5 hours since the last deployment")]
    return []


def check_queue(entry, version, deploys, now):
    """Only the top queued entry may be deployed, and only when its precondition holds."""
    if not entry:
        return [("queue", "the queue is empty")]
    v = []
    if version != entry.get("version"):
        v.append(
            (
                "queue",
                f"only the top entry {entry.get('version')} may be deployed, got {version}",
            )
        )
    if not entry.get("draft"):
        v.append(
            (
                "queue",
                f"{entry.get('version')} has no draft; author and submit the top entry's draft before deployment",
            )
        )
    if entry.get("status") == "review":
        v.append(("queue", f"{entry['version']} is awaiting incident draft review"))
    req = entry.get("requires") or {}
    if req.get("not_before") and now < float(req["not_before"]):
        v.append(
            (
                "queue_time",
                f"{entry.get('version')} may not deploy before its not_before time",
            )
        )
    if req.get("deployed") and not any(
        d.get("version") == req["deployed"] and d.get("status") in ("watch", "kept") for d in deploys
    ):
        v.append(("queue", f"{entry.get('version')} waits for deployment of {req['deployed']}"))
    if req.get("check10") and not any(
        d.get("version") == req["check10"] and d.get("status") in ("watch", "kept")
        and d.get("check10_ok_at") for d in deploys
    ):
        v.append(("queue_time", f"{entry.get('version')} waits until {req['check10']} passes check10"))
    approval = entry.get("owner_approval") or {}
    if approval.get("kind") == SEALED_SALES and version in {"v1.85", "v1.86"}:
        required = {"v1.84", "v1.87"}
        if version == "v1.86":
            required.add("v1.85")
        completed = {d.get("version") for d in deploys
                     if d.get("status") in ("watch", "kept") and d.get("check10_ok_at")}
        missing = sorted(required - completed)
        if missing:
            v.append(("queue_time", "sealed sales waits for check10 of " + ", ".join(missing)))
    if req.get("kept") and not any(
        d.get("version") == req["kept"] and d.get("status") == "kept" for d in deploys
    ):
        watching = any(d.get("version") == req["kept"] and d.get("status") == "watch" for d in deploys)
        v.append(("queue_time" if watching else "queue", f"{entry.get('version')} waits until {req['kept']} is kept"))
    return v


def check_rollback(target, deploys, now, snaps, restock, own_rollbacks):
    """Layer 2 may roll back only the newest deploy, while it is young, to a snapshot that exists."""
    v = []
    live = [d for d in deploys if d.get("status") in ("watch", "kept")]
    if not live or live[-1].get("version") != target:
        return [
            (
                "rollback",
                f"only the newest live deploy may be rolled back, got {target!r}",
            )
        ]
    d = live[-1]
    if now - d.get("ts", 0) > ROLLBACK_MAX_AGE_S:
        v.append(("rollback", f"{target} is older than 24 h; ask the owner"))
    if not d.get("prev") or d["prev"] not in snaps:
        v.append(("rollback", f"no snapshot for {d.get('prev')}"))
    if any(t >= now - 86400 for t in own_rollbacks):
        v.append(
            (
                "rollback",
                "this agent already rolled back once in the last 24 h; ask the owner",
            )
        )
    return v + check_window(restock, now)


def mode(live_flag, stop_flag, cycles, now):
    """'stop', 'dry' or 'live'. Live needs the owner's LIVE file and a completed dry period.

    `cycles` is the list of past decisions (dicts with ts, mode, ok, diagnosis). A dry cycle counts only when
    it finished and the model wrote a diagnosis."""
    if stop_flag:
        return "stop"
    dry = [c for c in cycles if c.get("mode") == "dry" and c.get("ok") and c.get("diagnosis")]
    if (
        live_flag
        and len(dry) >= DRY_MIN_CYCLES
        and now - min(c["ts"] for c in dry) >= DRY_MIN_HOURS * 3600
    ):
        return "live"
    return "dry"


def validate_proposal(p):
    """Shape of the model's answer. Anything else is rejected before any other check."""
    if not isinstance(p, dict):
        return [("proposal", "the answer is not a JSON object")]
    v = []
    if p.get("action") not in ACTIONS:
        v.append(
            ("proposal", f"action must be one of {ACTIONS}, got {p.get('action')!r}")
        )
    if not isinstance(p.get("tools", []), list) or not all(
        isinstance(t, str) for t in p.get("tools", [])
    ):
        v.append(("proposal", "tools must be a list of names"))
    for k in ("reason", "summary", "needs_owner"):
        if k not in p:
            v.append(("proposal", f"missing {k}"))
    return v


HARNESS_RELEASES.update({'v1.138': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '매입수량_견적관찰_25퍼센트_검사',
            'sha256': '83471d9d0465d3914fb43fc23eeca3d92829129e906093068558e892650c1e45',
            'base_sources_sha256': '5fab8206ee6429570389c3490f66b76807e05d135292f20e322740fe5936dd6e',
            'base_agent_sha256': '7523d09a537fb481e64e4856ae8a7a3810250021ff8e8b5b5c9e306cfe7eb769',
            'tools': ['restock'],
            'prev': 'v1.137',
            'base_goal_sha256': '58d34300edbb4d6cb31679258039de7db3c6b6dfd80dbbdeacd99b089d6855f8'}})


HARNESS_RELEASES.update({'v1.139': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '미가격 5분 뒤 임시 바닥가와 모델 입력값 표기',
            'sha256': '7800b47f6179eea49451b8d6107a3744b2142bf4d4299e32b06a1a3ba8119772',
            'base_sources_sha256': '197e6389699adbe9274aefa22047738b0c6c61c31332f36868e58bf2c009f908',
            'base_agent_sha256': '7523d09a537fb481e64e4856ae8a7a3810250021ff8e8b5b5c9e306cfe7eb769',
            'tools': ['price_rule'],
            'prev': 'v1.138',
            'base_goal_sha256': '58d34300edbb4d6cb31679258039de7db3c6b6dfd80dbbdeacd99b089d6855f8'},
 'v1.140': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '공급·미가격 참고값·품절 후보·포럼 언급 관찰과 인자 없는 고객 요약',
            'sha256': 'bcfc620c3b2c25850641a8a2604802b79c24c76e992d9813ec01f752f2b28e2b',
            'base_sources_sha256': 'c587938fcea6ac9c82afa9430362ae6666bd8360dda3137d20743670ec92473b',
            'base_agent_sha256': '7523d09a537fb481e64e4856ae8a7a3810250021ff8e8b5b5c9e306cfe7eb769',
            'tools': ['customers', 'look'],
            'prev': 'v1.139',
            'base_goal_sha256': '58d34300edbb4d6cb31679258039de7db3c6b6dfd80dbbdeacd99b089d6855f8'},
 'v1.141': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '모델이 고른 수량만 매입, 무결제 견적 미리보기와 인자 없는 통계 요약',
            'sha256': '8868c66dde5ba91aa95ae367f55172f5d83ec180a15d8f812f786a02e05af1c8',
            'base_sources_sha256': 'd76dff3fce3d19d6077ec08177902667dea620f9a268a917048213731c45807a',
            'base_agent_sha256': 'ce9e55a07b76310874de289f6de4bbff7c1942f0fb311ce9f6036a0a2e42ebb4',
            'tools': ['buy', 'stats'],
            'prev': 'v1.140',
            'base_goal_sha256': '086021f6da6c3a55bbc849e3150af03aaa7b251e7ff1467f656cbd4c396ef5f8'},
 'v1.142': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '모델 게시 본문, 실재고·가격·금지 표현·중복 확인',
            'sha256': 'b73bcfb2ba59544a28f7d2ded59118878254556b0f0ed2a957d4153463410db5',
            'base_sources_sha256': 'c71bb6a998f096d04f241499f5e4399c596d5059c7c4a37c553abc6e6f800cb9',
            'base_agent_sha256': 'c614a6e827cf6d65825f51e6c910bc0a5c9783653c4fb3d5fd32799714956137',
            'tools': ['forum_post'],
            'prev': 'v1.141',
            'base_goal_sha256': 'ae7b9da24c8bf1725436e04c5f0abda0f9b0f8274a3118736fd954720e43f4fa'},
 'v1.143': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '칭찬·질문과 지적의 사실 확인 답글 및 게시 도구 인자 연결',
            'sha256': 'ffb7886329b69a8f2a0139823a13b8005414a478a650b885816367a10c8aa0f9',
            'base_sources_sha256': 'a5388fa85d9a1b59e337a3ec2fda574cd23acceee1b7a7ef531ba80b8c307f25',
            'base_agent_sha256': 'c614a6e827cf6d65825f51e6c910bc0a5c9783653c4fb3d5fd32799714956137',
            'tools': ['forum', 'forum_watch'],
            'prev': 'v1.142',
            'base_goal_sha256': 'ae7b9da24c8bf1725436e04c5f0abda0f9b0f8274a3118736fd954720e43f4fa'},
 'v1.144': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '모델이 작성하는 소개와 직접 선택한 진열 상품의 재고·등급·가격 확인',
            'sha256': '6d10291fb473840808cdffe7981d7660ca7e3f0bed0df681fdd05006259d72cc',
            'base_sources_sha256': '397356b57eaad31fefa0ee014d8e90988a4839954d66b8b445154fde396b447d',
            'base_agent_sha256': 'b7a97c2d684b3b775810df5a543e9d3b9b2697bee522d2ebca0a78497ac8492a',
            'tools': ['card_writer'],
            'prev': 'v1.143',
            'base_goal_sha256': '707b39340ed901c6fee2ea7da5950ffdf80a4b4c8b398247670d5f91d2b9ae3e'},
 'v1.145': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '즉시 품절 안내, 모델 설정 단골 할인·제시 단위, 서명·예약·환불 바이트 보존',
            'sha256': '182c07b736bbeb7f941e067eb904071e2baf6c9a0507b30a3230c72668a410cc',
            'base_sources_sha256': '42c2a2b329de0d99b0ad25ecb44a0fe75de69927d20100ab1fdc45f6049939ee',
            'base_agent_sha256': 'b7a97c2d684b3b775810df5a543e9d3b9b2697bee522d2ebca0a78497ac8492a',
            'tools': ['price', 'shop_desk'],
            'prev': 'v1.144',
            'base_goal_sha256': '707b39340ed901c6fee2ea7da5950ffdf80a4b4c8b398247670d5f91d2b9ae3e'}})


HARNESS_RELEASES.update({'v1.146': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '실행 기록의 문자열 포럼 ID와 대량 이력 누락을 정상화하고 미게시 답글 확인을 보강',
            'sha256': '1f0b3e5a77bdd92a2666899cc013494464eaf576108d4366c2850cad7ddc62f8',
            'base_sources_sha256': '7060368995142e535635ceafc8e171be30c4fbebcde754143e12cda4aef95f3c',
            'base_agent_sha256': '59bc6dc765e96df34a440610eaafe119f5773449473c075b536d6a4e9f0c8dc5',
            'tools': ['forum', 'forum_post'],
            'prev': 'v1.145',
            'base_goal_sha256': 'c11d22abd9e79a4eb92090bdf711b0c42f882734e8d67178ce063eab232bccdc'}})


HARNESS_RELEASES.update({'v1.147': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '요청 등급의 보유량·보유 시간과 추가 매입 뒤 예상 소진 시간 관찰',
            'sha256': '8a22ac8d011f1e094babc6aa4cf3b8fe6581335be9755ce37a0c9abf7a4e21b0',
            'base_sources_sha256': '1e023a4d29bf450f91f3c2dbc89bac699e6442948825b50efe7cda4ca1969029',
            'base_agent_sha256': '59bc6dc765e96df34a440610eaafe119f5773449473c075b536d6a4e9f0c8dc5',
            'tools': ['buy', 'restock'],
            'prev': 'v1.146',
            'base_goal_sha256': 'c11d22abd9e79a4eb92090bdf711b0c42f882734e8d67178ce063eab232bccdc'},
 'v1.148': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '실제 151990번 지적 주문의 유일한 정산과 대조하고 필드별 불일치·게시 여부를 전달',
            'sha256': 'f558d610f046a301a18c1bc4aece658104545736c0169bafb2dab59b92d7bedf',
            'base_sources_sha256': '62a6f193aa963ce2d8ba7f02855f08327b00951916bd71af83ee098f7b2e3d17',
            'base_agent_sha256': '59bc6dc765e96df34a440610eaafe119f5773449473c075b536d6a4e9f0c8dc5',
            'tools': ['forum', 'forum_watch'],
            'prev': 'v1.147',
            'base_goal_sha256': 'c11d22abd9e79a4eb92090bdf711b0c42f882734e8d67178ce063eab232bccdc'}})


HARNESS_RELEASES.update({'v1.149': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '리뷰·좋아요 요청과 감사 표현을 구분하는 포럼 검사',
            'sha256': 'c5db38c3de8560dc25a54e9fdc5dd54302ac22b6711e057f1263bf5d5b94077a',
            'base_sources_sha256': 'da63f63be05ce10a641998106ada677632fc04aa031a212c7cdef1daf53962ee',
            'base_agent_sha256': '59bc6dc765e96df34a440610eaafe119f5773449473c075b536d6a4e9f0c8dc5',
            'tools': ['forum_post'],
            'prev': 'v1.148',
            'base_goal_sha256': 'c11d22abd9e79a4eb92090bdf711b0c42f882734e8d67178ce063eab232bccdc'},
 'v1.150': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '정산 후보 주문·중복 답글 상태와 세 번 실패 뒤 다음 공급 창까지 보류',
            'sha256': '1af0d874e230beb05e0cbd371267bed0138302d42b1bcc898c618e816e5dd297',
            'base_sources_sha256': '38fc623b3e59f7e923c281210ae745d27b751653c03f3be5d1b45e1083260072',
            'base_agent_sha256': '59bc6dc765e96df34a440610eaafe119f5773449473c075b536d6a4e9f0c8dc5',
            'tools': ['forum', 'forum_watch'],
            'prev': 'v1.149',
            'base_goal_sha256': 'c11d22abd9e79a4eb92090bdf711b0c42f882734e8d67178ce063eab232bccdc'},
 'v1.151': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '포럼 보류 사유와 메타가 기록한 반복 행동 근거를 look에 표시',
            'sha256': 'dd8e9893dac236e0166041451c28cd9a0b49badef2cfc8d26deba1dc61faa355',
            'base_sources_sha256': '0419988704b6ca5a891daad5a8086c919fb47310e3c12c721329c56fb4891d1b',
            'base_agent_sha256': '59bc6dc765e96df34a440610eaafe119f5773449473c075b536d6a4e9f0c8dc5',
            'tools': ['look'],
            'prev': 'v1.150',
            'base_goal_sha256': 'c11d22abd9e79a4eb92090bdf711b0c42f882734e8d67178ce063eab232bccdc'}})


HARNESS_RELEASES.update({'v1.152': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 전반적인 틀(리액트 루프·도구·메타)은 유지하면서 근본적으로 순위를 '
                       '올릴 수 있게 개선',
            'reason': '순위·매출 격차, 24시간 처리량·수요·회전, 열린 공급 창 자원 관찰',
            'sha256': 'd41917045ad86c2f219d02a8aa1a0dfcd6abcd28b9769998c4ba667bafd1d15e',
            'base_sources_sha256': 'b4a2477146f040b04405364b61082727de7d2921d91a188324262d206a8630bf',
            'base_agent_sha256': '59bc6dc765e96df34a440610eaafe119f5773449473c075b536d6a4e9f0c8dc5',
            'tools': ['look'],
            'prev': 'v1.151',
            'base_goal_sha256': 'c11d22abd9e79a4eb92090bdf711b0c42f882734e8d67178ce063eab232bccdc'},
 'v1.153': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 전반적인 틀(리액트 루프·도구·메타)은 유지하면서 근본적으로 순위를 '
                       '올릴 수 있게 개선',
            'reason': '시장 수요·회전·공급 창 상세 통계 및 도구 인자 안내',
            'sha256': '024f7e1296dd7824ca873e902d140e01630a869b7a60b3d050e0d74c76fcd21d',
            'base_sources_sha256': 'd00a708c21efad3d4ebca7f934610804882691cb07c601f325ea32b67db278c7',
            'base_agent_sha256': '59bc6dc765e96df34a440610eaafe119f5773449473c075b536d6a4e9f0c8dc5',
            'tools': ['stats'],
            'prev': 'v1.152',
            'base_goal_sha256': 'c11d22abd9e79a4eb92090bdf711b0c42f882734e8d67178ce063eab232bccdc'}})


HARNESS_RELEASES.update({'v1.154': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 근본적으로 맞는걸 모두 다해줘',
            'reason': '정상 매입·무결제 미리보기의 12개 입력 상한 제거와 다음 창 예약의 재고 관찰',
            'sha256': '5de827681114f248c46028ea6312b5f1e9a7d6128b5e121ed0e309372a301383',
            'base_sources_sha256': '9036633f68873fffbd1cf0ba3bc521b4c99c6bca99e251f67da0296f6b507ada',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['buy'],
            'prev': 'v1.153',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'}})


HARNESS_RELEASES.update({'v1.155': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 전반적인 틀(리액트 루프·도구·메타)은 유지하면서 근본적으로 순위를 '
                       '올릴 수 있게 개선',
            'reason': '시장 관찰과 품목 시세의 구분으로 운영 look 오류 수정',
            'sha256': 'c66606bb6d7db9db28c3d801034f1992aa31add133f194c12b917c5beb680bc6',
            'base_sources_sha256': 'b4a2477146f040b04405364b61082727de7d2921d91a188324262d206a8630bf',
            'base_agent_sha256': '59bc6dc765e96df34a440610eaafe119f5773449473c075b536d6a4e9f0c8dc5',
            'tools': ['look'],
            'prev': 'v1.151',
            'base_goal_sha256': 'c11d22abd9e79a4eb92090bdf711b0c42f882734e8d67178ce063eab232bccdc'},
 'v1.156': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 전반적인 틀(리액트 루프·도구·메타)은 유지하면서 근본적으로 순위를 '
                       '올릴 수 있게 개선',
            'reason': '시장 수요·단위 회전·공급 창 상세 통계',
            'sha256': '024f7e1296dd7824ca873e902d140e01630a869b7a60b3d050e0d74c76fcd21d',
            'base_sources_sha256': 'd3869b95056d252a91538ae99d2ba6c003c95adc3368243732e01163dc0dfc2e',
            'base_agent_sha256': '59bc6dc765e96df34a440610eaafe119f5773449473c075b536d6a4e9f0c8dc5',
            'tools': ['stats'],
            'prev': 'v1.155',
            'base_goal_sha256': 'c11d22abd9e79a4eb92090bdf711b0c42f882734e8d67178ce063eab232bccdc'},
 'v1.157': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 전반적인 틀(리액트 루프·도구·메타)은 유지하면서 근본적으로 순위를 '
                       '올릴 수 있게 개선',
            'reason': '매입 입력 상한 제거와 다음 창 예약의 보유·소진 관찰',
            'sha256': '5de827681114f248c46028ea6312b5f1e9a7d6128b5e121ed0e309372a301383',
            'base_sources_sha256': '8b7a7a093e868102b1fbd824fb71f296805e32f02f39c47ab552df372ab5c297',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['buy'],
            'prev': 'v1.156',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'}})


HARNESS_RELEASES.update({'v1.158': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '전체 공개 정산 비교가·등급 대체 출처와 정확한 식품 매입 검사',
            'sha256': '1bdde47f888a2d63d718b628f75dd661ee9981386b9066198c03684fa74d0ac7',
            'base_sources_sha256': '7f7f19bdb89f3ebb5eba2d619d7c85098f8715457043901fb4703afa1a837bf9',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['restock'],
            'prev': 'v1.157',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'}})


HARNESS_RELEASES.update({'v1.159': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '지각한 매입 선택을 다음 창에 보존하고 공식 키트 공급 예고 깨움',
            'sha256': 'a4894fe5ad959c8cb9ddfbb3ffdab7123696b9569cca67a0d37f9658e3a905c3',
            'base_sources_sha256': '219e065db1bae2243e34980865fd41870c8ac66920f5d6af86fd4f1882757055',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['buy'],
            'prev': 'v1.158',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'},
 'v1.160': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '우리 가격·공개 시세·점유율별 보유 시간과 미보유 수요 관찰',
            'sha256': 'a29f83717013059d478a8e1d14aecdb4f8e39e215d0b1be0a98edefc81c7db55',
            'base_sources_sha256': '0c6660f8060724ecf004c67c8f2dd9b58e916689cb0ef12ce72c2504a7b4d107',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['look'],
            'prev': 'v1.159',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'},
 'v1.161': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '등급별 24h 거래 점유와 부족 재고·가정 점유율 상세 관찰',
            'sha256': '688e91642065785c34152e7b2e2a10b22fff1fbb6bdf813530df244f8a18dd65',
            'base_sources_sha256': 'bbdcb8906b3cdda60d21d69dffbd36311277522512cc872a52b965cc13994ffa',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['stats'],
            'prev': 'v1.160',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'}})


HARNESS_RELEASES.update({'v1.162': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '공개 정산 자료가 미수집일 때 비교가 없는 SKU로 오판하는 경로 방지',
            'sha256': 'c261f9805196f483fc05c44f400cb597397c9970d9e65c5ed15a4126befbb032',
            'base_sources_sha256': '1357ed05bd644b7218e7ac4f6af40c2e39ebb6587819950c34f7338d7b50a249',
            'base_agent_sha256': '042e055559fdbb5eaf7c4a39d1f07de25a648556764959ccef7c326eda07ee72',
            'tools': ['restock'],
            'prev': 'v1.161',
            'base_goal_sha256': '0c0d7808205c24a1dba53ffe4080a04bbb83732df7ce4a646a90844255d1c3ba'}})


HARNESS_RELEASES.update({'v1.160': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '우리 가격·공개 시세·점유율별 보유 시간과 미보유 수요 관찰',
            'sha256': '2235fe2ad1ca6f205c69eef2d715a607e016617af81466128dd83b42be49c771',
            'base_sources_sha256': '0c6660f8060724ecf004c67c8f2dd9b58e916689cb0ef12ce72c2504a7b4d107',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['look'],
            'prev': 'v1.159',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'},
 'v1.161': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '등급별 24h 거래 점유와 부족 재고·가정 점유율 상세 관찰',
            'sha256': '37aa2af4caf84e11d93658e291b63e784170349927851baeca768131488499f1',
            'base_sources_sha256': '3305e6c8870c10f04df594a79f1c7f70eba280978f54003c6d2fe06afa9c77bb',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['stats'],
            'prev': 'v1.160',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'},
 'v1.162': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '공개 정산 자료가 미수집일 때 비교가 없는 SKU로 오판하는 경로 방지',
            'sha256': 'c261f9805196f483fc05c44f400cb597397c9970d9e65c5ed15a4126befbb032',
            'base_sources_sha256': 'c398d30ca3b34d4bce7fbadb5a38becf99879fe3834018f03114d6470fbd416b',
            'base_agent_sha256': '042e055559fdbb5eaf7c4a39d1f07de25a648556764959ccef7c326eda07ee72',
            'tools': ['restock'],
            'prev': 'v1.161',
            'base_goal_sha256': '0c0d7808205c24a1dba53ffe4080a04bbb83732df7ce4a646a90844255d1c3ba'}})


HARNESS_RELEASES.update({'v1.160': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '우리 가격·공개 시세·점유율별 보유 시간과 미보유 수요 관찰',
            'sha256': '17d5b60c87b208d9119394bbd2496e3ce3ed39d0588ed60ef476b657c23b7e4f',
            'base_sources_sha256': '0c6660f8060724ecf004c67c8f2dd9b58e916689cb0ef12ce72c2504a7b4d107',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['look'],
            'prev': 'v1.159',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'},
 'v1.161': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '등급별 24h 거래 점유와 부족 재고·가정 점유율 상세 관찰',
            'sha256': '8cd457dab490ebe0a5b725b718e4b7e01c4c3f6f23915701e297a1ab2bda867a',
            'base_sources_sha256': '9862636706b334d8a0420f93d7d7718028a8ad151acf2720eec558b6eb782ab8',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['stats'],
            'prev': 'v1.160',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'},
 'v1.162': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '공개 정산 자료가 미수집일 때 비교가 없는 SKU로 오판하는 경로 방지',
            'sha256': 'd0afb26ac8c1fd4c7aad2aed0e253d4aa426ae4d372f14ab9af23d38106d6b1f',
            'base_sources_sha256': 'cd0a42571db952c867bdf54df96fbd8c137a673d7a558604ccadc621c1b0a6e5',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['restock'],
            'prev': 'v1.161',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'}})


HARNESS_RELEASES.update({'v1.163': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'sha256': '5ac33504b4e00a5457d131eddfd8369ac5bb3ae93d9de45bedc10b7eb68e010a',
            'base_sources_sha256': '364f913f2b1ea1722a214749b6f424a7fcf5435c98111a1c58a50f1e0e330df3',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.162',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': '0abf2e9aee98ebe3fc88e4af02c27757bca6ce86ee0012a2fe83a20bd68ab632',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': 'bf6f97f8ad22b4d7f1e0758a09bc371f6ea0891aeb03d490478eaaeaa08578b7',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.166': {'kind': 'shop_harness_overhaul',
            'reason': '공급 첫 화면에 시장 처리량×하한차 상위 견적 후보 세 품목과 25% 예산',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '7bd4afa3a76483cdd9a8caa5f66cfd624badd31b10422d00e99582f50b1f17e4',
            'base_sources_sha256': '9862636706b334d8a0420f93d7d7718028a8ad151acf2720eec558b6eb782ab8',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['look'],
            'prev': 'v1.160',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'},
 'v1.161': {'kind': 'shop_harness_overhaul',
            'reason': '등급별 24h 거래 점유와 부족 재고·가정 점유율 상세 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '8cd457dab490ebe0a5b725b718e4b7e01c4c3f6f23915701e297a1ab2bda867a',
            'base_sources_sha256': '2b999dbc0a194febed81d1e29c66d1432957662a61332e73a4741699860cec90',
            'base_agent_sha256': '7cc1d83fb14410566e8b7560ca9c2bf417e727bfafab63a1aa1986ecd3d6c60b',
            'tools': ['stats'],
            'prev': 'v1.166',
            'base_goal_sha256': 'bf78643f687f09d9a48c639ddda0ae83e92e3051b2f0d59443f53a32b084a323'},
 'v1.162': {'kind': 'shop_harness_overhaul',
            'reason': '공개 정산 자료가 미수집일 때 비교가 없는 SKU로 오판하는 경로 방지',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'd0afb26ac8c1fd4c7aad2aed0e253d4aa426ae4d372f14ab9af23d38106d6b1f',
            'base_sources_sha256': '2e87be03deaefcb1c4540ed4286f3b7f3d3049abb39f5b09f86f832d7fcae830',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['restock'],
            'prev': 'v1.161',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5ac33504b4e00a5457d131eddfd8369ac5bb3ae93d9de45bedc10b7eb68e010a',
            'base_sources_sha256': '294301869b8bb715e0be15593734ed4229f6c6aaa90876ffb4f789e9f9400ce3',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.162',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': '16eb3bc3ca152d0c7e5d9de819fc21101bfe11a2d76f03cd9e989bcc9835fb05',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': 'a522bc7e3dd56678b77ee1d0c59b60ac518b03ce8276d9341671370b9496aeb8',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'cb4b87f533b5e12610d9793559745ac0a410f0a494a9a7a8522112ae1ae02b8b',
            'base_sources_sha256': '294301869b8bb715e0be15593734ed4229f6c6aaa90876ffb4f789e9f9400ce3',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.162',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': '98d15f81a1fb965042f0cb1d96fe71ef634b3dc30cbb4107c541ef3785d76701',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '1b0b6035c5ee69f0354c0efb4358c014876b3dc8adceda64b971748ab8914b2f',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.162': {'kind': 'shop_harness_overhaul',
            'reason': '공개 정산 자료가 미수집일 때 비교가 없는 SKU로 오판하는 경로 방지',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '16f0df8ddfdebceee940e9097eaf924bafb2dc3c9fc82072bee1ff460a7e64d2',
            'base_sources_sha256': '2e87be03deaefcb1c4540ed4286f3b7f3d3049abb39f5b09f86f832d7fcae830',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['restock'],
            'prev': 'v1.161',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'cb4b87f533b5e12610d9793559745ac0a410f0a494a9a7a8522112ae1ae02b8b',
            'base_sources_sha256': 'c2c7385ad2de0ca83b1aa6bbaa67a8e9e7cb44ba5cbf3ad320d42422c84bb34a',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.162',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': '111a222d11ece97dc51ed8e459ec6238a1c1262f4a3ee3d7defc8346a3735963',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '9d6b157b0b06a292407259df75a65a249c1ab4d223898dedc990c61299f04109',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.162': {'kind': 'shop_harness_overhaul',
            'reason': '공개 정산 자료가 미수집일 때 비교가 없는 SKU로 오판하는 경로 방지',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '1308dd3dd93fb3aba92294f8ff98bc5b1859b11cbc9d8708db778aebdd58ea4e',
            'base_sources_sha256': '2e87be03deaefcb1c4540ed4286f3b7f3d3049abb39f5b09f86f832d7fcae830',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['restock'],
            'prev': 'v1.161',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'cb4b87f533b5e12610d9793559745ac0a410f0a494a9a7a8522112ae1ae02b8b',
            'base_sources_sha256': '5ae90ea4ca02f83287a95114e67b93d1609a8968c193e72c958409e2fea19338',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.162',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': 'd57318abf2fbd94521a307da46a12c04c2935d9a44dd1547b750215e182a709e',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '7a4b2eaf813087fe549216ee86e70b48a4a928b9a7be4febecae0cc17ca76305',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.167': {'kind': 'shop_harness_overhaul',
            'reason': '실제 서버 공급 3분 동안 견적 후보와 종료 시각 표시',
            'message': 'owner 2026-12-10: 공급 3분 전체를 써서 선택한 품목 견적을 받고 요청 등급과 무관하게 '
                       '실제 등급으로 검사',
            'sha256': '7c825d29f5c83e89bdc4bd0dccfe3b6f1f745c6394f6c4471922b7f3f124e520',
            'base_sources_sha256': '5ae90ea4ca02f83287a95114e67b93d1609a8968c193e72c958409e2fea19338',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.162',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'cb4b87f533b5e12610d9793559745ac0a410f0a494a9a7a8522112ae1ae02b8b',
            'base_sources_sha256': '21939f3a3668dfab273e37127dddea2a3fa878f36c37c246a446857d4241de96',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.167',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': '267ef9a20a105d3aa46ed840d4c1e134414f1dae5db9713876f5ecd2028a49a3',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '6d8bcc8e8bbaf8bfbe5cdde86cf4733e403764806dbbd588636d92b863ede563',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'cb4b87f533b5e12610d9793559745ac0a410f0a494a9a7a8522112ae1ae02b8b',
            'base_sources_sha256': '21939f3a3668dfab273e37127dddea2a3fa878f36c37c246a446857d4241de96',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.167',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': '267ef9a20a105d3aa46ed840d4c1e134414f1dae5db9713876f5ecd2028a49a3',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '6d8bcc8e8bbaf8bfbe5cdde86cf4733e403764806dbbd588636d92b863ede563',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '02c18ff42770694e63988c3d142274087bd71b93495a920023101fa0e2ebc34e',
            'base_sources_sha256': '21939f3a3668dfab273e37127dddea2a3fa878f36c37c246a446857d4241de96',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.167',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': '705997bf9b386221596e1769c8b2ed4553474a00b26d97aa6393345b57859835',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': 'f60e050991b49ab584cda2534c248e8f30b2fc652c3fb4d802ea0856b2f085e8',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '78b572782c00ffdbba33bc9fbc23ae299ad5bce544dc66945d0a0240462f5699',
            'base_sources_sha256': '21939f3a3668dfab273e37127dddea2a3fa878f36c37c246a446857d4241de96',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.167',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': 'f3f3ddbb5d789b91710134132292a86435a5a4f42480b40ffaab5cf990eef55d',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '594d97eca367bea7c633461b6f8265efafde4b09c91bb2667f08e9d25ebdb7c0',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.169': {'kind': 'shop_harness_overhaul',
            'reason': '매입 경로에서 남은 자동 상한과 과거 기준을 제거하고 실제 견적 등급별 손익과 승인 안전선만 검사',
            'message': 'owner 2026-12-10: 매입 감소 원인을 추적하고 기존 금액·등급·잔고 기준 외 제한은 '
                       '관찰로 전환',
            'sha256': '53686dcded31d88e8be9957db07dc6de53616888e912ed85d9baca1473d9a7fe',
            'base_sources_sha256': '21939f3a3668dfab273e37127dddea2a3fa878f36c37c246a446857d4241de96',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['restock'],
            'prev': 'v1.167',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '78b572782c00ffdbba33bc9fbc23ae299ad5bce544dc66945d0a0240462f5699',
            'base_sources_sha256': '52a251ecb410e9e3964d532140f69e0152135a2e6d09daf31530e5808a1a5e48',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.169',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': 'abe4fa9de50ae563cb1fb7a193df38364dde8ac8071fe4d92331248f4c78573b',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '7e121a82c4c2ae9798633fedcdff1da18bc70cbe922e9c7ff7b1133080d9ede3',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.170': {'kind': 'shop_harness_overhaul',
            'reason': '실제 C등급 견적에 72시간 이내 공개 C 정산과 현재 C 재고 0개를 검사',
            'message': 'owner 승인 2026-12-10: C등급은 공개 장부 72시간 내 같은 SKU C 판매와 현재 C '
                       '재고 0개일 때만 매입',
            'sha256': '14b7ec1963de9ff16cc207e45897e76b021c52e616ea2ca02b95edf07bb2ca27',
            'base_sources_sha256': '52a251ecb410e9e3964d532140f69e0152135a2e6d09daf31530e5808a1a5e48',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['restock'],
            'prev': 'v1.169',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '78b572782c00ffdbba33bc9fbc23ae299ad5bce544dc66945d0a0240462f5699',
            'base_sources_sha256': '3bebb8fc748f802091307e09fb5149b57e2fa0cc441323f669def4d2f63b0e65',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.170',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': '45fb30855bd8b9475c5cbcd895c1c3ccffe8a403a5cb58e9bfd3ec343e3be09a',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': 'a9b34b6a6243cf625759d85e99f673e26e6831a80fd589351f594d2da264f99c',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.171': {'kind': 'shop_harness_overhaul',
            'reason': '여러 품목 견적을 같은 공급 창에서 순회하고 금액 안전선 안에서 실제 무작위 로트를 다시 요청',
            'message': 'owner 요청 2026-12-10: 에이전트가 고른 여러 SKU를 3분 창에서 마감 15초 전까지 '
                       '순회 견적',
            'sha256': '80ffdfbbc9431f75003b336993b103728f8db8dce29cb3be957d6f8538892542',
            'base_sources_sha256': '3bebb8fc748f802091307e09fb5149b57e2fa0cc441323f669def4d2f63b0e65',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['restock'],
            'prev': 'v1.170',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '78b572782c00ffdbba33bc9fbc23ae299ad5bce544dc66945d0a0240462f5699',
            'base_sources_sha256': 'ae9aacdac9a200145db563373fe7fe6cb1bcf9b26b70f9757e9ac8e5ce63f1c5',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.171',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': 'b078e5a9529ae6d16947e6ce5107edcb25c4c0f97a681e41de3f3b0589ac4479',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '67f534e8c499c1ae37ae6fe10bd8ec65fd359d684b9700fff43b3996c7fa24cb',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.171': {'kind': 'shop_harness_overhaul',
            'reason': '여러 품목 견적을 같은 공급 창에서 순회하고 금액 안전선 안에서 실제 무작위 로트를 다시 요청',
            'message': 'owner 요청 2026-12-10: 에이전트가 고른 여러 SKU를 3분 창에서 마감 15초 전까지 '
                       '순회 견적',
            'sha256': '047dbebd9357c7abcebbe431e81b10f61e69950dcaad93e72c03680f90bae454',
            'base_sources_sha256': '3bebb8fc748f802091307e09fb5149b57e2fa0cc441323f669def4d2f63b0e65',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['restock'],
            'prev': 'v1.170',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.172': {'kind': 'shop_harness_overhaul',
            'reason': '관리 도구가 열린 창 예약을 먼저 집행할 때 그 결과를 첫 관찰 줄에 표시',
            'message': '2026-12-10 owner 확인: 공식 키트 원본 유지, 도구가 실행되면 먼저 예약을 집행하고 '
                       '결과를 첫 줄에 표시',
            'sha256': 'a0e73cb93a8b157b45420db74e14868dd986518c98e312ed95554905ffdd930f',
            'base_sources_sha256': '89e579bdd60cbe83bea4a62d6cd04f446a4ed39c410beb6d9430a1ea74286135',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.171',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'af0458d1135e1fbafbdef40e9c15038671abd639a63b4c12214b3c55e3994698',
            'base_sources_sha256': 'f7402ddf8696e154aabdf701a18f8cad2796f203df9032667b37c3fce997b4c1',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.172',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'dce29076c58dc797aa2751962579eb97bff0bdf178766c50e6d4b81b4c479944',
            'base_sources_sha256': '478dda71be22f66a05fb7c0549d960328b646633f9186736fa16f5a931d7bb79',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': 'fd051dea0d53050eb0848231621113cc12843308870515bfe666579898cada21',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '4a15fa65fd1079015d9f83ad1f9ed4a2540fc61dd6b9493f12f3abbfddb53950',
            'base_sources_sha256': 'f7402ddf8696e154aabdf701a18f8cad2796f203df9032667b37c3fce997b4c1',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_post'],
            'prev': 'v1.172',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '7a96706a626a36e2caa0ca3188731bdffa800a860053d9d19d061253a79a4ce3',
            'base_sources_sha256': '3d544e8c0c6895a20b393ac132954754bd74a1181794022e1de54ba355d2b9ae',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': 'c87b0441ad4a1276e8d9374f661f5f25d42736f266e14596a58dfe891c1a4bfd',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'e126558471a4a7f9461ff1743676102c07cde79f62f10460c1c21800bff06e7b',
            'base_sources_sha256': '6ff4b0520cd66238eae20685e0cbbe6916c96845e486210ef53c7a0131a4b542',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '94a5262c06099d42d8fde1e7c01aa917b9dae359798230c407614e2ea19d9028',
            'base_sources_sha256': 'ea793f438b9a4e8c6adb74e2db2c44d9d9242d60b85dbc2e64cc343ead0ff46e',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '1addcb9e45a00cfcefb295e158cb066ab07317c741cf393f4403c460c509021d',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '4a15fa65fd1079015d9f83ad1f9ed4a2540fc61dd6b9493f12f3abbfddb53950',
            'base_sources_sha256': 'f7402ddf8696e154aabdf701a18f8cad2796f203df9032667b37c3fce997b4c1',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_post'],
            'prev': 'v1.172',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'e5a73f6d874a24b8542fee3e777e27ff56f5b82359bcd66486a663b53dff4753',
            'base_sources_sha256': '3d544e8c0c6895a20b393ac132954754bd74a1181794022e1de54ba355d2b9ae',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': '78d0b34045079d995f0222daec5b2a66e631e44ddd6b0b28217553b05a1a9ed1',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'e126558471a4a7f9461ff1743676102c07cde79f62f10460c1c21800bff06e7b',
            'base_sources_sha256': '72c5a4472188947e2c062f6d13090550e04e511d0e96d139547f9b4f0c287ef1',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '94a5262c06099d42d8fde1e7c01aa917b9dae359798230c407614e2ea19d9028',
            'base_sources_sha256': 'edf5da58deb8fc084e7fd366de3ceae2e958f269ab3af7a450533b6cae98c7ce',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '1850d1bcd976e87541ed79e1c29577d68f153f24b6581e19fa59e00605f8e796',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.176': {'kind': 'shop_harness_overhaul',
            'reason': '같은 견적 ID가 다시 오면 수량을 중복 세지 않고 다른 품목부터 검사하며 만료 뒤 재견적',
            'message': 'owner 12-10 지시: 여러 SKU를 3분 창에서 순회하며 마감 15초 전까지 가능한 새 견적을 '
                       '받음',
            'sha256': '312835778d48d810dc122ae144ee371b5394beab125547fbf6aae41e69ae8aab',
            'base_sources_sha256': 'f7402ddf8696e154aabdf701a18f8cad2796f203df9032667b37c3fce997b4c1',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['restock'],
            'prev': 'v1.172',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '4a15fa65fd1079015d9f83ad1f9ed4a2540fc61dd6b9493f12f3abbfddb53950',
            'base_sources_sha256': '731d6f2934a0d3aee613cad4aa4393d2d286a2c935b0f9d135d310589b5cbc32',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_post'],
            'prev': 'v1.176',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'e5a73f6d874a24b8542fee3e777e27ff56f5b82359bcd66486a663b53dff4753',
            'base_sources_sha256': '380e3736dd35ac7e04386d788d26b7a276aa7dc5fa72f674225b5323f20f58c7',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': 'b7cd1a9d95724cf8319a6501e588d98e1e3a8bbb7f393ca1c1c1c6c763b4b1d7',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'e126558471a4a7f9461ff1743676102c07cde79f62f10460c1c21800bff06e7b',
            'base_sources_sha256': '34565694bbb233dcb5978d3e095f8cbd86e607baadf88908d61370ccc380e68a',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '94a5262c06099d42d8fde1e7c01aa917b9dae359798230c407614e2ea19d9028',
            'base_sources_sha256': '00f6548274e4dbb2f94f44d626183ab78a3dd1d9aee0453568824169f5f1f69e',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': 'ee35af632c43d17cfb3afd4a41ba13d8622d5a4030e9fb45710f7d96533b6ef0',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['customers'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'}})


HARNESS_RELEASES.update({'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'c330a901053aab3075d122e6ec96043f113481edca3b6ee8868200cad61f806c',
            'base_sources_sha256': '731d6f2934a0d3aee613cad4aa4393d2d286a2c935b0f9d135d310589b5cbc32',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.176',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '7e06610c0680a444c354550a2a011e53bc3df1972cc169d8021022b8910e12c0',
            'base_sources_sha256': '62ce66272e78e1250539248164d1f64b00841906a79c32de39f3cdc85764b476',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.177': {'kind': 'shop_harness_overhaul',
            'reason': 'stats 품목명·유일한 SKU 접두어를 전체 코드로 해석',
            'message': 'owner 12-10 01:30 점검: buy, price, stats에서 유일한 SKU 접두어와 '
                       '품목명을 전체 코드로 해석',
            'sha256': '57593669d5b47ee381cff2e3eead31c13df63b059dfc2eccc44bb29a1bc9a9bc',
            'base_sources_sha256': '667c0c1b077ff4ff1227a05ca2823c3dcb6063bc33a7e182b58e0a784784f629',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['stats'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '4a15fa65fd1079015d9f83ad1f9ed4a2540fc61dd6b9493f12f3abbfddb53950',
            'base_sources_sha256': '16409f19953373d24a98093b175e47f216ed9a11d60d62611b655cf50c548b8b',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['forum_post'],
            'prev': 'v1.177',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '2a6c562275f9ee2cfff0633d39407337bcf719c4474a8eab80a87ab8466e5e6a',
            'base_sources_sha256': '38d2ee3317ae12d6547533725b1012b444810404c501c35a61e968ef4b916639',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': '70e0158c92f776695c88078e26acecb558b740509410cda32c21975ad11ba05a',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': 'bdd965e531a17c8c6d622aadb8316f938a40dc32028a3cc80fbef47df4ee04f0',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['customers'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'}})


HARNESS_RELEASES.update({'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '92055e3eb956a702c9a0cb7bf97a87fd4a25e3245c6c84ac3a85424cc253ea1f',
            'base_sources_sha256': '38d2ee3317ae12d6547533725b1012b444810404c501c35a61e968ef4b916639',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': '8196088aa202e58ab71716d5263cf80644f05221eb0a197b2b99489be128f070',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': 'd4728bc9660150deec020e603c4bfe857b333dd9714ac4403939a31f8e0d8d6d',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['customers'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'}})


HARNESS_RELEASES.update({'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '2e5701926f531d8e4dd3019315f5fa2456d205666374bc83f0981a6a228aecb9',
            'base_sources_sha256': '731d6f2934a0d3aee613cad4aa4393d2d286a2c935b0f9d135d310589b5cbc32',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.176',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5409e6d1c0a17d84917117418922472a6ad59f9c3cfd8dd54b687904f4b49e65',
            'base_sources_sha256': '6695c72d539bc508f2b0540afbc8af35d1473345d6ce7eb1e04d4bfa118cb596',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.177': {'kind': 'shop_harness_overhaul',
            'reason': 'stats 품목명·유일한 SKU 접두어를 전체 코드로 해석',
            'message': 'owner 12-10 01:30 점검: buy, price, stats에서 유일한 SKU 접두어와 '
                       '품목명을 전체 코드로 해석',
            'sha256': '60bb6e82c83130da2b7c813011761c12b3d10ae9865959921438fa6692926197',
            'base_sources_sha256': '4b2b70c422f2323808f3346b26b2a0a4de2bada40c0628f4d5ddd1c279f79691',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['stats'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '4a15fa65fd1079015d9f83ad1f9ed4a2540fc61dd6b9493f12f3abbfddb53950',
            'base_sources_sha256': '8c63b515bf05777d25ac6d7f4bab4096c2ae17c28474efd570f4e4ca2ea6400b',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['forum_post'],
            'prev': 'v1.177',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '92055e3eb956a702c9a0cb7bf97a87fd4a25e3245c6c84ac3a85424cc253ea1f',
            'base_sources_sha256': '4323c3660c13e26dca6bf1d9373616a0ffad2a743536225d86cff9fa7e0254cd',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': '3d64b4e0d8ca39f8cb54a109c30e327fc3c556c160725c3a2ec4938d84dbba03',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '8ad4dcc88ee680505857531c1c0ea72d36e91c9bb91d03f8961f36a466f17b67',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['customers'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'}})


HARNESS_RELEASES.update({'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '2e5701926f531d8e4dd3019315f5fa2456d205666374bc83f0981a6a228aecb9',
            'base_sources_sha256': '731d6f2934a0d3aee613cad4aa4393d2d286a2c935b0f9d135d310589b5cbc32',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.176',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5409e6d1c0a17d84917117418922472a6ad59f9c3cfd8dd54b687904f4b49e65',
            'base_sources_sha256': '6695c72d539bc508f2b0540afbc8af35d1473345d6ce7eb1e04d4bfa118cb596',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.177': {'kind': 'shop_harness_overhaul',
            'reason': 'stats 품목명·유일한 SKU 접두어를 전체 코드로 해석',
            'message': 'owner 12-10 01:30 점검: buy, price, stats에서 유일한 SKU 접두어와 '
                       '품목명을 전체 코드로 해석',
            'sha256': '60bb6e82c83130da2b7c813011761c12b3d10ae9865959921438fa6692926197',
            'base_sources_sha256': '4b2b70c422f2323808f3346b26b2a0a4de2bada40c0628f4d5ddd1c279f79691',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['stats'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '4a15fa65fd1079015d9f83ad1f9ed4a2540fc61dd6b9493f12f3abbfddb53950',
            'base_sources_sha256': '8c63b515bf05777d25ac6d7f4bab4096c2ae17c28474efd570f4e4ca2ea6400b',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['forum_post'],
            'prev': 'v1.177',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '92055e3eb956a702c9a0cb7bf97a87fd4a25e3245c6c84ac3a85424cc253ea1f',
            'base_sources_sha256': '4323c3660c13e26dca6bf1d9373616a0ffad2a743536225d86cff9fa7e0254cd',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': '3d64b4e0d8ca39f8cb54a109c30e327fc3c556c160725c3a2ec4938d84dbba03',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '8ad4dcc88ee680505857531c1c0ea72d36e91c9bb91d03f8961f36a466f17b67',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['customers'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'}})


HARNESS_RELEASES.update({'v1.163': {'kind': 'shop_harness_overhaul',
            'reason': '정확한 견적 숫자·실패 원인·재검사 인자를 첫 응답에서 제공',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '42cea95be13c874924079772fdaed73571f1d06f7e608f2a36051ca514ac2194',
            'base_sources_sha256': '731d6f2934a0d3aee613cad4aa4393d2d286a2c935b0f9d135d310589b5cbc32',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['buy'],
            'prev': 'v1.176',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.164': {'kind': 'shop_harness_overhaul',
            'reason': '미가격 SKU, 시장 비교·하한과 실행 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5409e6d1c0a17d84917117418922472a6ad59f9c3cfd8dd54b687904f4b49e65',
            'base_sources_sha256': '8ba643668b5479f9bbe678a1826fccc3ecee133f05f6342b4de35320e2bc3d77',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['price'],
            'prev': 'v1.163',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.177': {'kind': 'shop_harness_overhaul',
            'reason': 'stats 품목명·유일한 SKU 접두어를 전체 코드로 해석',
            'message': 'owner 12-10 01:30 점검: buy, price, stats에서 유일한 SKU 접두어와 '
                       '품목명을 전체 코드로 해석',
            'sha256': '60bb6e82c83130da2b7c813011761c12b3d10ae9865959921438fa6692926197',
            'base_sources_sha256': '1fb46353459a04e1c58dfd9426e3129d0136954059643a7a7e2048128748ead9',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['stats'],
            'prev': 'v1.164',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '4a15fa65fd1079015d9f83ad1f9ed4a2540fc61dd6b9493f12f3abbfddb53950',
            'base_sources_sha256': 'e32239bff38e7dac4fdc3343229d10ee8b34f50aed89a4557b26db89237e083b',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['forum_post'],
            'prev': 'v1.177',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '92055e3eb956a702c9a0cb7bf97a87fd4a25e3245c6c84ac3a85424cc253ea1f',
            'base_sources_sha256': '4591ede173382b7d4cd693ca623319705665086b4b382a9fed23aa902ebb1cff',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': 'ffdd5684fe32427b75c19c6938d564463d6ee88219e584de1255ec95fe4c06bf',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': 'f64ee5db0c7dc485623679c040ac3840bfe0d7b49240159ca5b34dd708b39622',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['customers'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'}})


HARNESS_RELEASES.update({'v1.178': {'kind': 'shop_harness_overhaul',
            'reason': '단위 마진에서 이월 보관비 제외, 전체 견적 결제액으로 잔고와 25% 검사',
            'message': 'owner 12-10 확인: 단위 마진은 실제 원가와 수수료, 예산과 잔고는 보관비가 포함된 전체 '
                       '금액 검사',
            'sha256': 'b7b2ee8f400e6531c9167f53607b723e4b2866f51b9abb07c6c06a7ba4363224',
            'base_sources_sha256': 'e32239bff38e7dac4fdc3343229d10ee8b34f50aed89a4557b26db89237e083b',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['restock'],
            'prev': 'v1.177',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.179': {'kind': 'shop_harness_overhaul',
            'reason': '미납 보관비와 시간당 보관비 상위 재고 세 품목 관찰',
            'message': 'owner 12-10 확인: 단위 마진은 실제 원가와 수수료, 예산과 잔고는 보관비가 포함된 전체 '
                       '금액 검사',
            'sha256': '58ff4ddb8c2709187113e8e17e52da930d0ab63ea150f71c7f01a2e6af8a93dc',
            'base_sources_sha256': '049e05657202eff1cb3a847df41ccb9f46511d3a0481bdddb56a106f7b5259a7',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['look'],
            'prev': 'v1.178',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.180': {'kind': 'shop_harness_overhaul',
            'reason': '매입 견적에 미납 보관비·시간당 보관비와 단위원가 마진 표시',
            'message': 'owner 12-10 확인: 단위 마진은 실제 원가와 수수료, 예산과 잔고는 보관비가 포함된 전체 '
                       '금액 검사',
            'sha256': 'c1cc6f04721065b7902e273b7e5af67256abf27ca59170ed0ce3e1fb1b63576f',
            'base_sources_sha256': 'e11b5995731d2342f43423d4bf93110c1ded497aeff74c67b5d1638a6cccfe07',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['buy'],
            'prev': 'v1.179',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '4a15fa65fd1079015d9f83ad1f9ed4a2540fc61dd6b9493f12f3abbfddb53950',
            'base_sources_sha256': '2fba403eb7ada9b8f16b01ceb5bd62d4e6ad1d6803a3f009b9f4c6ff82c3a48b',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['forum_post'],
            'prev': 'v1.180',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '8e0f88dace3ee081e723dad1fb61052845befcc0576d6e58ac04353aa32dc799',
            'base_sources_sha256': '1df64a01510001dcabf1b616c04ac455f30b57263bab727fb0ef69bd4fc66f21',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': '96793d7c4713566fc68034f05309fbb80e84abfd9433ce42428eb562d05a9180',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': 'dfcac1a62f9ed04ab976e4d92917044165af47d31e82829b461977eb27d6bd18',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['customers'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'}})


HARNESS_RELEASES.update({'v1.178': {'kind': 'shop_harness_overhaul',
            'reason': '단위 마진에서 이월 보관비 제외, 전체 견적 결제액으로 잔고와 25% 검사',
            'message': 'owner 12-10 확인: 단위 마진은 실제 원가와 수수료, 예산과 잔고는 보관비가 포함된 전체 '
                       '금액 검사',
            'sha256': 'b7b2ee8f400e6531c9167f53607b723e4b2866f51b9abb07c6c06a7ba4363224',
            'base_sources_sha256': 'e32239bff38e7dac4fdc3343229d10ee8b34f50aed89a4557b26db89237e083b',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['restock'],
            'prev': 'v1.177',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.179': {'kind': 'shop_harness_overhaul',
            'reason': '미납 보관비와 시간당 보관비 상위 재고 세 품목 관찰',
            'message': 'owner 12-10 확인: 단위 마진은 실제 원가와 수수료, 예산과 잔고는 보관비가 포함된 전체 '
                       '금액 검사',
            'sha256': '58ff4ddb8c2709187113e8e17e52da930d0ab63ea150f71c7f01a2e6af8a93dc',
            'base_sources_sha256': '049e05657202eff1cb3a847df41ccb9f46511d3a0481bdddb56a106f7b5259a7',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['look'],
            'prev': 'v1.178',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.180': {'kind': 'shop_harness_overhaul',
            'reason': '매입 견적에 미납 보관비·시간당 보관비와 단위원가 마진 표시',
            'message': 'owner 12-10 확인: 단위 마진은 실제 원가와 수수료, 예산과 잔고는 보관비가 포함된 전체 '
                       '금액 검사',
            'sha256': 'fab465b3b8a262fb1a7010f5b4ad643c446fb94d4f989ff13390901a35664814',
            'base_sources_sha256': 'e11b5995731d2342f43423d4bf93110c1ded497aeff74c67b5d1638a6cccfe07',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['buy'],
            'prev': 'v1.179',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '4a15fa65fd1079015d9f83ad1f9ed4a2540fc61dd6b9493f12f3abbfddb53950',
            'base_sources_sha256': '2f5de162371cd36c199eae6559dda9348a50331a22b05b3ce16f5f5116d12458',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['forum_post'],
            'prev': 'v1.180',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '8e0f88dace3ee081e723dad1fb61052845befcc0576d6e58ac04353aa32dc799',
            'base_sources_sha256': '20508343668eafebe59e7e5a514afcf33ca328f59b6ddf5bc3faca936a934fc7',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': 'eee71ba2c1e26fb2970b901fea38b82a802d2a8c2ce5191cfc5a759ae8beab0c',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '17d5a4e87b9cfeb1edbfc756ec5aab6e963b3c3dc73d7c59ec44a23ab00e8d0d',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['customers'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'}})


HARNESS_RELEASES.update({'v1.181': {'kind': 'shop_harness_overhaul',
            'reason': '시장 inventory의 storage_due_with_next_lot를 실제 미납 보관비로 표시',
            'message': 'owner 12-10 요청: 보관비 미납액과 다음 로트에 붙는 실제 금액을 look·buy에서 관찰',
            'sha256': '8291314c1ff454396fa4b0f9f723713ec75d58f2b263e765a96cab795abfb7ab',
            'base_sources_sha256': 'e11b5995731d2342f43423d4bf93110c1ded497aeff74c67b5d1638a6cccfe07',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['look'],
            'prev': 'v1.179',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.180': {'kind': 'shop_harness_overhaul',
            'reason': '매입 견적에 미납 보관비·시간당 보관비와 단위원가 마진 표시',
            'message': 'owner 12-10 확인: 단위 마진은 실제 원가와 수수료, 예산과 잔고는 보관비가 포함된 전체 '
                       '금액 검사',
            'sha256': 'fab465b3b8a262fb1a7010f5b4ad643c446fb94d4f989ff13390901a35664814',
            'base_sources_sha256': 'f79546047f4a0d347d3a0e51a534caf4ef1ceefe00834833f96996f2ec297e28',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['buy'],
            'prev': 'v1.181',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '4a15fa65fd1079015d9f83ad1f9ed4a2540fc61dd6b9493f12f3abbfddb53950',
            'base_sources_sha256': 'cab5c88972bf942614fe7552b14af1fd37d793f309caea51128bcb43de98bac6',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['forum_post'],
            'prev': 'v1.180',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'e5cc9f30847b7f2450f4fa2b8419b1a22c1bb19b00ac116eae16afd1f460942a',
            'base_sources_sha256': '251968d2a9888ea3ae0623001ed5eb27c6635b6fb818c45d6c41ae9abddd11fc',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'f598539e2069f58a650f66dd86f00cf0bdcedca5db451b749a34e16888aeed0c',
            'base_sources_sha256': 'd4e02f40c70ed2a3c9e152ca5fbbba5a7a678dc8d9002c0dfcbf35f33ca83dbf',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': '5185d1d693c258597623090c6b86cadbf168394ffb191bc6f0e077b1d457d2a6',
            'base_sources_sha256': '81d17d06591010145c4e37b25975874a31f55a9ffa2414114f508a224311a53d',
            'base_agent_sha256': '484c4153f5ab92b5a414603a900e67db8be9ca66978c67c79256955d073f232b',
            'tools': ['customers'],
            'prev': 'v1.175',
            'base_goal_sha256': '665d7c0934892b43847ee4f9abe50dc258d494a58978bbaadf0d9ae68c0c65e2'}})


HARNESS_RELEASES.update({'v1.182': {'kind': 'shop_harness_overhaul',
            'reason': '라운드 종료 목표와 현금·공급창 기준을 명시하고 미리보기 뒤 실행 가능한 buy 인자 표시',
            'message': 'owner 12-10 요청: 12-14 23:59까지 판매 점유율과 현금 증가를 올리고, 매입은 시장 '
                       '수요와 여러 품목을 기준으로 판단',
            'sha256': 'cfa86bb325d3debd9f1a9ed64cc89a0d438ee0da7709ca74d7f04c83db60b263',
            'base_sources_sha256': 'cab5c88972bf942614fe7552b14af1fd37d793f309caea51128bcb43de98bac6',
            'base_agent_sha256': '4642f30ea785e9724fe85ce3929b6bde8ac1da3fbd47c3ec7466cc164c792630',
            'tools': ['buy'],
            'prev': 'v1.180',
            'base_goal_sha256': '4dd50300afc641a03c7efd48992f3d878cb18166ec10ffb752ddd104e64e3d76'},
 'v1.183': {'kind': 'shop_harness_overhaul',
            'reason': '잔고와 번 돈·창 예산 집행률을 구분하고 시장 점유 가정과 복수 SKU 매입 예시 표시',
            'message': 'owner 12-10 요청: 12-14 23:59까지 판매 점유율과 현금 증가를 올리고, 매입은 시장 '
                       '수요와 여러 품목을 기준으로 판단',
            'sha256': '9e21b7fbfb5c6ed1562caf2508a7222521f8dcc66de17d055a4a840853c89e51',
            'base_sources_sha256': 'f3f51dc4d2aaab2f81cbe19ce1845498f0b793dba1623f73f9c36d6d05339452',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.182',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'},
 'v1.174': {'kind': 'shop_harness_overhaul',
            'reason': '정확히 같은 포럼 본문만 최근 1시간 중복 검사, 진열 시세와 단골 할인 검증, 미확정 답글 확인',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '8e464e6d51340ee6fdfff6686061d65520f999fa5207f9d1dc2dc09a7e9cac2d',
            'base_sources_sha256': '375b4e3a6bd43d012619c18a9aa52880332f85bb27b887b0bd8ce516dd19d00c',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['forum_post'],
            'prev': 'v1.183',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'},
 'v1.173': {'kind': 'shop_harness_overhaul',
            'reason': '놓친 문의의 품목·가격·단골 재방문과 검증 가능한 포럼 글 후보 관찰',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': '49b0e0b4c9dfcab42bfc87c4108e242c73313bea8d30bf9123036072c167dd93',
            'base_sources_sha256': '84503be4a548b4dd8cc0e07173ad4b131a502397c6f35d7f283bee81fd36ef78',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.174',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'},
 'v1.175': {'kind': 'shop_harness_overhaul',
            'reason': '구체 사실을 검증하면서 안전한 확인 답글과 공통 정산 사실 허용',
            'message': 'owner 12-10 승인: 놓친 수요를 관찰로 매입에 반영하고 단골 재방문과 포럼 게시를 개선',
            'sha256': 'e3e96f81e1029885ae53003617008475eee3aa91e4a6dec29a9484f8a4c13e39',
            'base_sources_sha256': 'ebb61bacf4f9b279e5e134568a961e210394189777226b008e7bd4a90d84398d',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['forum_watch'],
            'prev': 'v1.173',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'},
 'v1.165': {'kind': 'shop_harness_overhaul',
            'reason': '품절 수요와 시장 표본·견적 인자를 한 번에 관찰',
            'message': 'owner 2026-12-09: 이제 틀은 어느 정도 갖춰졌으니 순위를 높이기에 집중해줘',
            'sha256': 'c1a47ca95e98d25b7539258e55fc28110483bdc4f272ea586f60f33541dae108',
            'base_sources_sha256': '6a74903de6e9e20a0fb082b47d2b462e7cb0c9c11a479fafd60b5e7545ffda54',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['customers'],
            'prev': 'v1.175',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.184': {'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2',
            'base_sources_sha256': 'c796aa9cd7fe4f5b62b5f2ea184cf1ff8440c488dda575ece932bd459e8911b3',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-10 포럼 게시 개선 지시: 공급 후·가격 변경·재입고 때 게시 초안을 짧은 관찰에 '
                       '표시',
            'prev': 'v1.165',
            'reason': '실측 look에서 1,500자 제한에 가려진 검증 가능한 포럼 초안과 미가격 조치를 앞에 표시',
            'sha256': 'a0bda5c0dfac85ec6e971a5b1a2a029413389afe89cb1fba2e1bcea4aef3110d',
            'tools': ['look']}})


HARNESS_RELEASES.update({'v1.189': {'kind': 'shop_harness_overhaul',
            'reason': '재고 24시간 회전·동일 등급 최저 경쟁 정산과 하한 차이·가격 후보·장기 공산품·단골 할인 관찰',
            'message': 'owner 12-10 결정: 손해 없이 경쟁 가격보다 싸게 팔 여유를 관찰하고, 매입과 가격은 '
                       '에이전트가 정함',
            'sha256': 'f3d95e3ff2ad635141641cb2e205f06891dd5ac1f29fcf5778e5ae7d7c56bb8a',
            'base_sources_sha256': '6fd11535ae43584f1890dad30c5320e2a0c40dc0b77047b0678d74f0500f36b0',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.184',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'},
 'v1.190': {'kind': 'shop_harness_overhaul',
            'reason': '매입 초안의 재고 일수와 견적의 같은 등급 경쟁 최저가 및 p25 순이익 표시',
            'message': 'owner 12-10 결정: 손해 없이 경쟁 가격보다 싸게 팔 여유를 관찰하고, 매입과 가격은 '
                       '에이전트가 정함',
            'sha256': 'b741e02bb90af7f34c3e55f859fae89c6a41df1b86a11abc76ed920ebb27d0cf',
            'base_sources_sha256': 'fe82381f6447051cb68cdb5042fd4afc8dd82596ded669dfd7a453e6e8e45aa1',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy'],
            'prev': 'v1.189',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.191': {'kind': 'shop_harness_overhaul',
            'reason': '시장 관찰 파일을 여는 매입 경로의 time 누락 복구와 실운영 경로 재연',
            'message': 'owner 12-10 결정: 손해 없이 경쟁 가격보다 싸게 팔 여유를 관찰하고, 매입과 가격은 '
                       '에이전트가 정함',
            'sha256': 'b3a9b548bfa156628748b4fc69e6e295c91f3f6d8d16ab781cae2b615f38bf76',
            'base_sources_sha256': 'fe82381f6447051cb68cdb5042fd4afc8dd82596ded669dfd7a453e6e8e45aa1',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy'],
            'prev': 'v1.189',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.191': {'kind': 'shop_harness_overhaul',
            'reason': '시장 관찰 파일을 여는 매입 경로의 time 누락 복구와 실운영 경로 재연',
            'message': 'owner 12-10 결정: 손해 없이 경쟁 가격보다 싸게 팔 여유를 관찰하고, 매입과 가격은 '
                       '에이전트가 정함',
            'sha256': 'fe64bd16792839b1b705c094747f61e9daf8b460b358e3909afba5207d8ae356',
            'base_sources_sha256': 'fe82381f6447051cb68cdb5042fd4afc8dd82596ded669dfd7a453e6e8e45aa1',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy'],
            'prev': 'v1.189',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.192': {'kind': 'shop_harness_overhaul',
            'reason': '공급 창 매입 관찰의 길이 제한 안에 경쟁 최저가·p25와 재고일수를 유지',
            'message': 'owner 12-10 결정: 손해 없이 경쟁 가격보다 싸게 팔 여유를 관찰하고, 매입과 가격은 '
                       '에이전트가 정함',
            'sha256': '8aae59aa3c3dc14273bca1f3569f73a8f10e2f93b2b46afa55c345505c812084',
            'base_sources_sha256': 'a10225fb1f6c7db330f2ff7aa002d7385774636815fde74f0fc3934321a53091',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy'],
            'prev': 'v1.191',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.193': {'kind': 'shop_harness_overhaul',
            'reason': '판매 중인 등급은 중앙값, 24시간 무판매·장기 적체·C 및 등급 하락 재고만 처분 가격 후보',
            'message': 'owner 12-10 정정: 싸게 파는 건 처분용만, 판매 중인 등급은 중앙값 기준 후보로',
            'sha256': 'df278f569abfb30d00f1b12baa673251b11be363c40951c8e748b795e22b557a',
            'base_sources_sha256': 'c0b03042585110af115c5978ef13135373676905c864c99a25fdae775508334a',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.192',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.194': {'kind': 'shop_harness_overhaul',
            'reason': '정상 진열과 동일한 가격 호출에는 변경 없음 표시, 미등록·임시 재고는 계속 등록',
            'message': 'owner 12-10 지시: 이미 같은 가격이면 변경 없음으로 응답하고 다음 후보에서 제외',
            'sha256': '2b2fef06f02843086d02fefb76fc4f32e0c7f082f87904d57385061e712adbe3',
            'base_sources_sha256': '13f9ac882e6e6a08ff4dbf636fbc407d7d271e5c1f4d785411d19a26d910c3af',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['price'],
            'prev': 'v1.193',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.195': {'kind': 'shop_harness_overhaul',
            'reason': '이미 적용한 공산품 가격 후보 제거, 쌀 B 실제 진열가별 판매·매출 시간당 비교',
            'message': 'owner 12-10 지시: 이미 적용한 가격 후보 제외, 쌀 B 두 가격의 시간당 판매와 매출 관찰',
            'sha256': 'b80794cb583e116059f77192ed94f8d731006b6d05d463daa3bf7c983c3281c5',
            'base_sources_sha256': 'b3c61aa8fab9b60e8cd4c35201d91bc3f3523003c6ff6785d2f223d1aee37033',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.194',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.195': {'kind': 'shop_harness_overhaul',
            'reason': '이미 적용한 공산품 가격 후보 제거, 쌀 B 실제 진열가별 판매·매출 시간당 비교',
            'message': 'owner 12-10 지시: 이미 적용한 가격 후보 제외, 쌀 B 두 가격의 시간당 판매와 매출 관찰',
            'sha256': 'c6e79d5743fd079570bc42dd3a061cc104953591b612199a6a45c867a38bbdac',
            'base_sources_sha256': 'b3c61aa8fab9b60e8cd4c35201d91bc3f3523003c6ff6785d2f223d1aee37033',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.194',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.196': {'kind': 'shop_harness_overhaul',
            'reason': '실제 진열가별 판매·매출·순이익 시간당 관찰과 바닥 이상 가격 후보 순위',
            'message': 'owner 12-10 지시: 시간당 실매출을 기준으로 가격 후보를 관찰하고 가격 선택과 순번을 기록',
            'sha256': '5ab86707dcc6c2708b99d9e2dc176232c53c3027dda8c363ffe541d3a0dd0223',
            'base_sources_sha256': '358ab67abab0f85ba44006e2b8ca3f28e2288c86efc48e31c3a9c3f9b5f1709f',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.195',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'},
 'v1.197': {'kind': 'shop_harness_overhaul',
            'reason': '동일 가격 응답에 선택 순번과 실제 진열가별 순위 표시 및 선택 기록',
            'message': 'owner 12-10 지시: 시간당 실매출을 기준으로 가격 후보를 관찰하고 가격 선택과 순번을 기록',
            'sha256': '63f54c95e3b97fe036ca67ba08eecf29159f1fba1ef90efa03a3e4f665fb23de',
            'base_sources_sha256': '985dc3e2d63f54c9fccb3f457bd4aa45570eebc76671446e3a5bb03d9b978e80',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['price'],
            'prev': 'v1.196',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.196': {'kind': 'shop_harness_overhaul',
            'reason': '실제 진열가별 판매·매출·순이익 시간당 관찰과 바닥 이상 가격 후보 순위',
            'message': 'owner 12-10 지시: 시간당 실매출을 기준으로 가격 후보를 관찰하고 가격 선택과 순번을 기록',
            'sha256': '8cb5142aa9d34602c30c2d8029cf330e2745a413b35ae627ec12302d9f534e9a',
            'base_sources_sha256': '358ab67abab0f85ba44006e2b8ca3f28e2288c86efc48e31c3a9c3f9b5f1709f',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.195',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'},
 'v1.197': {'kind': 'shop_harness_overhaul',
            'reason': '동일 가격 응답에 선택 순번과 실제 진열가별 순위 표시 및 선택 기록',
            'message': 'owner 12-10 지시: 시간당 실매출을 기준으로 가격 후보를 관찰하고 가격 선택과 순번을 기록',
            'sha256': '63f54c95e3b97fe036ca67ba08eecf29159f1fba1ef90efa03a3e4f665fb23de',
            'base_sources_sha256': '3eb2a6dd2137bf3e32641afa2a02e3ea7dfb814b62e6cc95f0649d9f379e4e36',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['price'],
            'prev': 'v1.196',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.198': {'kind': 'shop_harness_overhaul',
            'reason': '격리되지 않은 신규 재고 가격도 순위 표본 대기 상태와 선택 기록을 남김',
            'message': 'owner 12-10 지시: 가격 도구가 각 선택 순번과 근거를 기록하며 새 재고도 관찰을 표시',
            'sha256': '77c091c27425084f2b1f6c1c433e8c5fbb7fb828e2e71f2ad12439b910724eb5',
            'base_sources_sha256': '94d5c4bc96e90cba24f88ea4c50b35401c4e3beaba984776b928383ea8ed26ab',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['price'],
            'prev': 'v1.197',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.198': {'kind': 'shop_harness_overhaul',
            'reason': '격리되지 않은 신규 재고 가격도 순위 표본 대기 상태와 선택 기록을 남김',
            'message': 'owner 12-10 지시: 가격 도구가 각 선택 순번과 근거를 기록하며 새 재고도 관찰을 표시',
            'sha256': 'f7efc5d97c36cca5c357bd0710ca8965efc912d52039c55e99c471268e5b178e',
            'base_sources_sha256': '94d5c4bc96e90cba24f88ea4c50b35401c4e3beaba984776b928383ea8ed26ab',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['price'],
            'prev': 'v1.197',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.199': {'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2',
            'base_sources_sha256': '024ef72255aef1662248f64c21b5f5000bc63278e19d1c424621534586426f4f',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-10 승인: 보호 바이트 밖의 품목 매칭과 결제서 해시 검증 로그만 수정',
            'prev': 'v1.198',
            'reason': '손님이 지정한 상품만 제시하고, 서명 코드는 그대로 둔 채 결제서의 해시 및 예약 만료를 관찰 '
                      '기록으로 남김',
            'sha256': '745a4591c40a48ed80d7e35322f4f0e927166282b324cc0bcb4e86d78ec1ad24',
            'tools': ['shop_desk']}})


HARNESS_RELEASES.update({'v1.200': {'kind': 'shop_harness_overhaul',
            'reason': '조건에 맞지 않은 문의의 실제 요청 관찰과 토큰 해시로 장부 결제를 연결',
            'message': 'owner 12-10 지시: 품절 문의를 관찰에 포함하고 발급한 결제서 해시를 나중 정산과 대조',
            'sha256': '63811d4c5f19d1782aaf3e7894869f24a75e7e03744cf61db1029b67018caa93',
            'base_sources_sha256': '2fe33604eed7cb936f44ca494a76fa1e30e7ca909725aaa3fec288da196a88f6',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.199',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.201': {'kind': 'shop_harness_overhaul',
            'reason': '1,500자 관찰에서 최근 품절 문의 행이 잘리던 오류 수정',
            'message': 'owner 12-10 지시: 다섯 품절 요청이 실제 놓친 수요 관찰에 보이는지 확인',
            'sha256': '9189a883cfd6195c8b78921e29619cf6fba0e7f05cc1aebaae327e1b5396a978',
            'base_sources_sha256': '1b371f5b532bc152f91893f93d8196774735f014a18df4e65174bd94d1cc0f43',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.200',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.202': {'kind': 'shop_harness_overhaul',
            'reason': '실재고·게시 검증에 맞는 다음 호출과 최근 판매 대비 재고 관찰',
            'message': 'owner 12-10 "응 포럼이랑 가격 도구 고쳐줘", 재고 일수 관찰 추가 승인 '
                       'msg_fdd2bd4742b9',
            'sha256': '0a3ab3abaf61a17335ccd756e4135ff8fea68fb270e0e002bcd7569c98b35367',
            'base_sources_sha256': '70e4c529beb4f86314034d06df25de1955534e83261043627fb5484e015dd910',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy', 'forum', 'look', 'price'],
            'prev': 'v1.201',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.203': {'kind': 'shop_harness_overhaul',
            'reason': '봉인 정산의 품목이 늦게 확인돼도 최근 판매와 재고 시간의 범위를 표시',
            'message': 'owner 12-10 "응 포럼이랑 가격 도구 고쳐줘", 재고 일수 관찰 추가 승인 '
                       'msg_fdd2bd4742b9',
            'sha256': '9e2dc949dd859bc011adab7b5c69225b44abc0f230e64a496fde10f2bbfd07f9',
            'base_sources_sha256': 'b8d4696f1bb9aaf879baa4a14481b1668d09d223f6f30c98c0e49c1418369ef6',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy', 'look'],
            'prev': 'v1.202',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.204': {'kind': 'shop_harness_overhaul',
            'reason': '장부 갱신·봉인 정산의 판매 품목 확인·시세 없는 품절 후보와 포럼 가격 관찰 복구',
            'message': 'v1.204 후속 관찰 수정안과 정기 장부·봉인 정산·1개 시험 매입 승인 '
                       'task_a2f76e8f2457',
            'sha256': '4dc2b142b67e06961047b35ea2bb4e900475a4793eedbf38abbbe2b02f6e6fc7',
            'base_sources_sha256': '43b925150b44c463410021bf43b24e1830a17883061b16623683d52a52dd1a03',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy', 'look', 'price'],
            'prev': 'v1.203',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.205': {'kind': 'shop_harness_overhaul',
            'reason': '실측 재고 시간을 매입 첫 줄에 표시하고 재매입 관측 근거 기록',
            'message': 'finite-cover-next 후속 관찰 수정과 재매입 3시간 측정 승인 '
                       'task_d3e45724e9cd',
            'sha256': '89123999c96850951306762664817d30763e2cdb0914f5126bd473042467a196',
            'base_sources_sha256': '0992ca852d6295b4d3b664269ca82c005a5a3f8f25743e95a0da7e3d9ebe5bb7',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy'],
            'prev': 'v1.204',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.206': {'kind': 'shop_harness_overhaul',
            'reason': '보유 재고가 공급 간격보다 긴 품목만 한 번 보류 후 이유 확인',
            'message': 'owner 2026-12-11 item 82: 한 번 되묻기 승인',
            'sha256': 'a7e87c4d7bfeba0e94d84e5d406a542c89f2170009a8e537c9d142e76c332565',
            'base_sources_sha256': '9e954cc6219d72c5cc4f42142a09510dc887373af6289ba33b90bb2fa7325f5e',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy'],
            'prev': 'v1.205',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.207': {'kind': 'shop_harness_overhaul',
            'reason': '다음 도구 후보를 같은 전이의 후속 3시간 판매·현금·재고 회전으로 정렬하고 과다 재고 때 buy와 '
                      '동일가 재설정을 첫 후보로 밀지 않음',
            'message': '2026-12-11 owner 단일 결정 “응 그렇게 넘겨줘”',
            'sha256': '5224041178e99492436afe5f56b3494a77f8b833646b059079cda2cbe9ae6e51',
            'base_sources_sha256': '49160130eecb4c0adc12baf63245ca7480b436d55f65217a99aa762cb6168220',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy', 'forum', 'look', 'note'],
            'prev': 'v1.206',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.208': {'kind': 'shop_harness_overhaul',
            'reason': '실제 품절 응답의 문의 조건과 공급 카탈로그를 확인해 시험 매입 근거의 SKU 연결 오류와 누락을 '
                      '고침',
            'message': 'owner 상시 방침: 오류·실패·누락은 바로 고침, 12-08·12-10 손님 요청을 매입에 반영',
            'sha256': 'a5853abe7892bed9c057b980faed6ceafb7e27bbf9ec498cb78c4416834ef859',
            'base_sources_sha256': 'a88ac48f19347baac87c07addca20935d92c45b8ddbe44a6dca5ffc864e28839',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.207',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.211': {'kind': 'shop_harness_overhaul',
            'reason': 'customers가 잘못 연결된 과거 품절 SKU를 다시 권하던 누락을 고치고 검증된 1개 시험 '
                      '후보를 앞에 표시',
            'message': 'owner 상시 방침 오류·실패·누락은 바로 고침. 12-08·12-10 손님 요청을 매입에 반영',
            'sha256': '810cf4316d6320c7c6acbd14c4b50d24b755642e9ef28945aa410f8d2aa7177b',
            'base_sources_sha256': '7e4757579850f9b877062fafd553d2c953d4b8c4c2ad729d14d979176757c5d2',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['customers', 'look'],
            'prev': 'v1.208',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.212': {'kind': 'shop_harness_overhaul',
            'reason': 'inspect_supply 상세가 원시 품절 집계를 다시 보여 주던 누락을 고치고 look과 '
                      'customers의 검증 SKU 집계를 공유',
            'message': 'owner 상시 방침 오류·실패·누락 즉시 적용. 12-08·12-10 손님 요청을 매입에 반영',
            'sha256': 'd46ca4209cfe5976f7f5783952f15eed92c6f22a72609668b37494c4cb97c9f8',
            'base_sources_sha256': '0f917a130173658be8c63ec356a3a1781c63f2259d7fad5778c11f477405b79a',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['customers', 'look'],
            'prev': 'v1.211',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.245': {'kind': 'shop_harness_overhaul',
            'reason': 'A·B 품절 수요의 공급 간격 수량과 고가 재고를 관찰 앞에 표시하고 C 재고의 잘못된 매입 보류 수정',
            'message': '12-12 Market expert 작업 지시 task_93071fd040ff의 메타 fast 배포 범위. owner 12-10 판매 점유율 우선, '
                       '12-11 재고시간·무판매일 때만 되묻기, 12-12 점유율 후속 작업',
            'sha256': 'dd46ff5191d3c1a0dc4812f37d41a82e009bca5fec1fc5911096483d2d4b7ef3',
            'base_sources_sha256': '8838c031ea6430a473a4c7cf6f5c84a13723acc6ff5a269d5bdc04ca7b325d88',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy', 'look'],
            'prev': 'v1.212',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.246': {'kind': 'shop_harness_overhaul',
            'reason': '공급 간격 권장량을 우리 판매 속도로 추정하고 매입액의 예상 현금 회수 시간 표시',
            'message': '12-12 Market expert task_93071fd040ff 후속 지시 msg_e75d55938ff0. 현금 회수 추정 변경을 현재 활성 버전 '
                       '위에 단독 fast 배포',
            'sha256': '1bc44cfd5f63fd5d45e3df6879638bea10bd76222bfbf3a78ca7284e509d87ef',
            'base_sources_sha256': 'a7605d72bbe06ae0c8b353e7e181a58be48fbbaf3ff710e0ded9f469e3e28eb8',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['look'],
            'prev': 'v1.245',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.249': {'kind': 'shop_harness_overhaul',
            'reason': '라운드 마감 전 재고 정리 관찰, 12-14 00시 매입 중단, 12시 이후 처분 바닥 예외',
            'message': 'owner 12-12 마감 정리 직접 결정. 확인을 마친 Market expert 전달 msg_64f7dc0d7826.',
            'sha256': 'c9a11e7a1d8ee319eca46dd85cb9110d18da5631b9389d6868fbc73a3f2672f9',
            'base_sources_sha256': 'cb548df59f3a0b9ab31c021920da1b3513fd4e8d793d1c8e351b7783344eb088',
            'base_agent_sha256': 'aafa694926aa9fe07feca5fcfcc3178e814a58fd58c4f64d44fbaafd1e093429',
            'tools': ['buy', 'look', 'price_rule'],
            'prev': 'v1.247',
            'base_goal_sha256': 'e0f58bd66ff29766c0a6d85799a35dde1b63873cb06569cf1f3dfa1a274909e2'}})


HARNESS_RELEASES.update({'v1.250': {'kind': 'shop_harness_overhaul',
            'reason': '확인된 C등급 냉장고 한 대에 212크레딧 수수료 바닥 적용 및 즉시 진열',
            'message': 'owner 12-12 냉장고 즉시 처분 직접 결정. 확인을 마친 Market expert 전달 msg_3fabb253e9aa.',
            'sha256': '882359795fb973187c2abb584d2a3b71a0a80cf2ed157d7ff70160c12a2e1742',
            'base_sources_sha256': 'ff9308780e1f2117ae012f30a83939e659dfaa2407c5e931f93be7b128497d5f',
            'base_agent_sha256': '71d8571886db871b141f404cac7a36babd5d7bfdad0b9145663b4a2cd9cbcb76',
            'tools': ['look', 'price_rule'],
            'prev': 'v1.249',
            'base_goal_sha256': '58c85931d3069c0b0777e41151b0158c99326a02641e9fe035b420b4c7ba1e79'}})


HARNESS_RELEASES.update({'v1.268': {'kind': 'shop_harness_overhaul',
            'reason': '냉장고 한 대 판매 안내가 누락되지 않도록 처분 관찰에 검증된 포럼·선택 안내 후보 표시',
            'message': '12-12 Market expert의 냉장고 관찰 후속 지시 msg_042b1579fb85와 기존 fast 배포 범위.',
            'sha256': '449f04c7a48830293b87a87edbbca4b6ad15db81e0f153395858262d5720bd99',
            'base_sources_sha256': 'ef308de2e6337d4983d0f985c682bd2067ac8721ef5d6ee08377f267c207c38e',
            'base_agent_sha256': '71d8571886db871b141f404cac7a36babd5d7bfdad0b9145663b4a2cd9cbcb76',
            'tools': ['look'],
            'prev': 'v1.260',
            'base_goal_sha256': '58c85931d3069c0b0777e41151b0158c99326a02641e9fe035b420b4c7ba1e79'}})


HARNESS_RELEASES.update({'v1.275': {'kind': 'shop_harness_overhaul',
            'reason': '장부 단골 갱신, 단골 냉장고 안내 및 look·price 마감 예상 잔량',
            'message': 'owner 12-12 단골 안내와 마감 예상 잔량 직접 결정. Market expert 전달 msg_11b6498a9a3f, '
                       'msg_3f93076ca0c0, msg_682d7bf2f4ea.',
            'sha256': 'abef662e1c99850d3ef1fb1226d44d8968ea4850c9d9a6d1c1896bbbbe31b6e7',
            'base_sources_sha256': 'f59d5f994f67dd2b1409ee12cad1b284c907b79d461cd37bb269be8cd7f911c7',
            'base_agent_sha256': '71d8571886db871b141f404cac7a36babd5d7bfdad0b9145663b4a2cd9cbcb76',
            'tools': ['customer_book', 'look', 'shop_desk'],
            'prev': 'v1.268',
            'base_goal_sha256': '58c85931d3069c0b0777e41151b0158c99326a02641e9fe035b420b4c7ba1e79'}})


HARNESS_RELEASES.update({'v1.276': {'kind': 'shop_harness_overhaul',
            'reason': '공산품 개별 하한과 식품 정오 범위를 일치시키고 빠른 품목의 매입 근거를 표시',
            'message': 'Market expert 배정 task_24d16014a58e / ctx_dc475fa805a9. 12-05 즉시 오류 교정 상시 방침 및 12-12 owner 식품 '
                       '처분 범위 결정.',
            'sha256': '956167bda37eecdd446d566535fdafa61c2d9119c4db5bef2810dfc7ecb62751',
            'base_sources_sha256': '89af16bdb4fc67f4556033b120346a9067daf472c56cbdb80b05903d5db05e27',
            'base_agent_sha256': 'f6b6c8d270663ddd4ee0fbaa10371c33e87d219e9a167d08858a3af065b491d2',
            'tools': ['look', 'price', 'price_rule', 'shop_desk'],
            'prev': 'v1.275',
            'base_goal_sha256': 'e2273a46178e16f7f5208a66385ea9686e93a48d6e7ecd9176fdda699721ce8a',
            'checkout_floor': True}})


HARNESS_RELEASES.update({'v1.277': {'kind': 'shop_harness_overhaul',
            'reason': '확정·보류·거절·정산 미확인 수량과 확정분 가격 호출을 매입 첫 화면에 표시',
            'message': 'owner 12-12 채팅 리액트루프만으로 이 시장에서 효과적으로 운영할 수 있는 하네스를 astra로 개선해줘. Market expert '
                       'task_1ff57a00e45d ctx_e3c1eb6a47dc.',
            'sha256': '18983b7567f192c16103f233d57c246986d87ea7ea27914efecdb3d31e5c0060',
            'base_sources_sha256': '37e2e0985689b68c2c0e2e2db7b6ba3a1e6ac35899c7763fc09642fd5f7aa103',
            'base_agent_sha256': 'f38f50b37ebca2ab234a1eee68c73b7d33882a6f576753a004e41c6860e06d84',
            'tools': ['buy'],
            'prev': 'v1.276',
            'base_goal_sha256': 'b74d750cba3d0c382370015871fe90ee59098631473a027c1a0230659eb4c5d2'}})


HARNESS_RELEASES.update({'v1.278': {'kind': 'shop_harness_overhaul',
            'reason': '실행 가능한 세 가지 이내 관찰·짧은 상세 조회와 미가격 모델 직접 결정',
            'message': 'owner 12-12 채팅 리액트루프만으로 이 시장에서 효과적으로 운영할 수 있는 하네스를 astra로 개선해줘. Market expert '
                       'task_1ff57a00e45d ctx_e3c1eb6a47dc.',
            'sha256': '920dc1881c1112f8e2e3d6b9d857fac19c4488f2d5339379e8021d67ac231d2a',
            'base_sources_sha256': 'dab6f1a2fd36c0831fb2185e911498c57c0792edb304787e6a5b996aa88a7e84',
            'base_agent_sha256': 'f38f50b37ebca2ab234a1eee68c73b7d33882a6f576753a004e41c6860e06d84',
            'tools': ['inspect_mentions', 'inspect_supply', 'look', 'price_rule'],
            'prev': 'v1.277',
            'base_goal_sha256': 'b74d750cba3d0c382370015871fe90ee59098631473a027c1a0230659eb4c5d2'}})


HARNESS_RELEASES.update({'v1.279': {'kind': 'shop_harness_overhaul',
            'message': 'Market expert task_24d16014a58e / ctx_dc475fa805a9 및 v1.278 담당 조율 msg_70362c8edab6.',
            'reason': '후속 의사결정 화면에서 공급 예상량·1개 회수 예정 시각·순마진 동시 표시 복구',
            'sha256': 'c7b81f2f435f48639be0d5c0abc9dfc3133158e090181589b92954a7d15f3dfe',
            'base_sources_sha256': 'c173ae7b614e0b499661894470b8a048f059a9470371dafc3ae9b08a6f10ea8a',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['look'],
            'prev': 'v1.278',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.280': {'kind': 'shop_harness_overhaul',
            'reason': '거절된 동일 견적과 메모·조회 반복 안내를 접고, 순위 문구와 견적 근거를 온전히 표시',
            'message': 'owner 12-12 채팅 리액트루프만으로 이 시장에서 효과적으로 운영할 수 있는 하네스를 astra로 개선해줘. Market expert '
                       'task_1ff57a00e45d ctx_e3c1eb6a47dc.',
            'sha256': '29ea5bf63101fb8cb7e860ce8e215078aa64e9c7193f6b229e95c10f3455c9b7',
            'base_sources_sha256': 'e8addb6f19706c99f56b8f4ae94176ff24f564801520d1c2b1ad335356f4fd0c',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['buy', 'inspect_supply', 'look'],
            'prev': 'v1.279',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.281': {'kind': 'shop_harness_overhaul',
            'reason': '열린 공급 창의 수량별 마지막 매입 현금 차이와 대기·후속 매입 비교 및 마감 전환',
            'message': 'owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 적용할까요? 답변 셋 다 적용. task_b160456d1f63 '
                       'ctx_1b3c22958b48',
            'sha256': 'a165f71ef2649caebc13e88efb2ef10aebb654e23ae140ad8cda6f68a69b1ba2',
            'base_sources_sha256': '19105e97a45b64ca849e5d2bacb28041de303303241cf7eca917b4a2faa0fe97',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['buy', 'look'],
            'prev': 'v1.280',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.282': {'kind': 'shop_harness_overhaul',
            'reason': '6시간 문의·제시·정산·카드 차이, 미충족 수요와 직전 결과·게시 시각·중복 후보 접기',
            'message': 'owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 적용할까요? 답변 셋 다 적용. task_b160456d1f63 '
                       'ctx_1b3c22958b48',
            'sha256': '1ffbffa5016eaa2cbacaed18fbb0fcf26c7a838bee89fbc8842bd5b39bbf7885',
            'base_sources_sha256': '26bc859ca085f3855c05637ada4438b30c93f4df19bbf1cb2545121cd87de24f',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['buy', 'look'],
            'prev': 'v1.281',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.283': {'kind': 'shop_harness_overhaul',
            'reason': '같은 글의 미변경 재조회만 접고 새 불만·환불, 공급 비교와 카드 누락을 함께 표시',
            'message': 'owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 적용할까요? 답변 셋 다 적용. task_b160456d1f63 '
                       'ctx_1b3c22958b48',
            'sha256': 'a4dd1fbd56f8167ff26931b99468444cb365d083dc9389d517ab47a006543562',
            'base_sources_sha256': 'a0b36cf6340e3a102c737535cb0e047c8be33e003b75d01a0504523399237f66',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['look'],
            'prev': 'v1.282',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.286': {'kind': 'shop_harness_overhaul',
            'reason': '상품·손님·결정 기억 연결, 등급별 노출 보정과 모형 오차, 상태가 일치하는 분석 근거 표시',
            'message': 'owner 12-12 채팅 라운드 뒤 기술 방향 이것도 지금 바로 구현해서 적용해줘. 그리고 남은 시간 동안 효과를 봐보자. task_43f38fa7a151 '
                       'ctx_02c9201332a4',
            'sha256': '5837fe8a0f53c4df7ffb7893b12702f95daf3f12310635d33b2a8b70924e37ef',
            'base_sources_sha256': '8761ebcfb7552ec29c9d0dba41f4547c1452b140338fef59a202ca945671903a',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['look'],
            'prev': 'v1.283',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.287': {'kind': 'shop_harness_overhaul',
            'reason': '견적 보관비가 0이어도 재고 미납액을 유지하고 혼합 견적은 등급별 수요·원가로 계산',
            'message': 'owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 적용할까요? 답변 셋 다 적용. task_b160456d1f63 '
                       'ctx_1b3c22958b48',
            'sha256': '59745258d5fcdac767e41fa24c95c0f2374a8aff30a72406758de8f42fd824f4',
            'base_sources_sha256': 'beafee41f4cfd7aa872fdf7ecd2de8700e1526de23f5658f2d78ff9f8daa141f',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['look'],
            'prev': 'v1.286',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.288': {'kind': 'shop_harness_overhaul',
            'reason': '미충족 빠른 품목의 10·20개까지 비교, 매입 중단과 마감 수요 및 미납 증가와 후속 면제 표시',
            'message': 'owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 적용할까요? 답변 셋 다 적용. task_b160456d1f63 '
                       'ctx_1b3c22958b48',
            'sha256': 'daa833304b62bfcd21f6ee444c1d2251e175d1855ed5eb37c27d3af2af17f883',
            'base_sources_sha256': 'dc9a59ca3fc0e4de58b9604a606feff4f38e086f8b204d776fad28b3e711e87a',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['look'],
            'prev': 'v1.287',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.289': {'kind': 'shop_harness_overhaul',
            'reason': '짧은 재고 노출의 단일 표본 외삽을 제외하고 매입 비교에 시장 점유율·재고 판매시간·미충족 근거 표시',
            'message': 'owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 적용할까요? 답변 셋 다 적용. task_b160456d1f63 '
                       'ctx_1b3c22958b48',
            'sha256': 'b1faf37ef1c08adafb9f577760de543eae52c1483a02d94f8e9bed7e2e69a9e2',
            'base_sources_sha256': 'd81a57abd7f5e963ddf716ede1f871efe013fb81acace1ae04210e25b71dca1a',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['look'],
            'prev': 'v1.288',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.290': {'kind': 'shop_harness_overhaul',
            'reason': '품절 중 판매 0을 수요 상한에서 제외하고 보정 수요를 미리보기와 보류 재고 시간에 연결',
            'message': 'owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 적용할까요? 답변 셋 다 적용. task_b160456d1f63 '
                       'ctx_1b3c22958b48',
            'sha256': '1defd5a63667c2a8a5d7cb195c2d38b40ec637d4532b97180a43c09ce8872016',
            'base_sources_sha256': '8eace7149a058ec703d29be52d1d9de8515d39cdf5a8e79368936e2332a3ae15',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['buy'],
            'prev': 'v1.289',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.291': {'kind': 'shop_harness_overhaul',
            'reason': '한 개와 함께 예산 내 현금 증가 추정 묶음의 개별 미리보기 호출 표시 및 실견적 교체',
            'message': 'owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 적용할까요? 답변 셋 다 적용. task_b160456d1f63 '
                       'ctx_1b3c22958b48',
            'sha256': '99e06547ea763b42a6dc643d6af56780b2b40019f8cefa49f681af9a6d028166',
            'base_sources_sha256': 'b2480f5e919a98483f57fddb76429dd277316ad39a4eedb86e48e008abb2dbc7',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['buy', 'look'],
            'prev': 'v1.290',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.292': {'kind': 'shop_harness_overhaul',
            'reason': '첫 관찰·매입 미리보기·처분 화면에서 같은 유효 재고 버전의 예측 공유, 외삽 근거 표시',
            'message': 'owner 12-12 채팅 라운드 뒤 기술 방향 이것도 지금 바로 구현해서 적용해줘. 그리고 남은 시간 동안 효과를 봐보자. task_43f38fa7a151 '
                       'ctx_02c9201332a4',
            'sha256': 'f867ff7c73b78bd8d6ebf874fd71a28c80d2f10d2cb0f6dcd370d3975461d571',
            'base_sources_sha256': '76c4eacd81e710d0f13cf521258203f5e908bd2e91b28d93f89e3c559dcb2237',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['look'],
            'prev': 'v1.291',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.293': {'kind': 'shop_harness_overhaul',
            'reason': '12시간 보유 재고와 판매 혼동 해소, 마감 시각·현금·재고와 수량별 비용을 중립적으로 표시',
            'message': 'Market expert msg_6b0bd38368a1 중립 관찰 및 메모 정정. owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 '
                       '워커에게 맡겨 바로 적용할까요? 답변 셋 다 적용. task_b160456d1f63 ctx_1b3c22958b48',
            'sha256': 'c67e16a5da093640b59e259be5a622eed6ffc3462b7dc1572e3a167daa10c0de',
            'base_sources_sha256': 'a9e16bb55525365951f65350d961a4ed1124c5b30dbc6869d68eb2f30a4a76df',
            'base_agent_sha256': '7b507c47880ec3f953c1c0061aedc13a5ae7005c1a3baf8eda80e4e9e0813653',
            'tools': ['buy', 'inspect_supply', 'look'],
            'prev': 'v1.292',
            'base_goal_sha256': 'bfcdf6309958cec88fdfd9c42ceb0221204ff0f02d92c75af9cf94927141a3ad'}})


HARNESS_RELEASES.update({'v1.294': {'kind': 'shop_harness_overhaul',
            'reason': '품절 후보와 후속 관찰에 수량별 비교 참조와 판매 간격 표시',
            'message': 'msg_78a8b497b89a 수량별 표시. owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 적용할까요? 답변 '
                       '셋 다 적용. task_b160456d1f63 ctx_1b3c22958b48',
            'sha256': '3c4932804962ecd3ece4233728c7780d24d171f89c4a3d555baad321656db7e0',
            'base_sources_sha256': '8390b61f579abf0e6df57a27e45b74becb20fe5f19be957d3c6ce1b0dc95ecfa',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['inspect_supply', 'look'],
            'prev': 'v1.293',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.295': {'kind': 'shop_harness_overhaul',
            'reason': '가격 변경 시 재고 단위·등급이 일치하는 유효 수요만 유지하고 기존 가격 권고 폐기',
            'message': 'owner 12-12 채팅 라운드 뒤 기술 방향 이것도 지금 바로 구현해서 적용해줘. 그리고 남은 시간 동안 효과를 봐보자. task_43f38fa7a151 '
                       'ctx_02c9201332a4',
            'sha256': '1a308e9ebedda3c35ec77c229489bfcc7a0f8379359a2c78f726f8031f9cba62',
            'base_sources_sha256': 'c1838214c185e905a93cb322ba890ec417c9649fdcf986d0a69fd367a549a3a6',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['look'],
            'prev': 'v1.294',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.296': {'kind': 'shop_harness_overhaul',
            'reason': '실제 보유시간·품절 후 입고와 보류 사유 표시, 매입 정산 후 이전 견적·미납 무효화',
            'message': 'msg_c556898e4b0f 보유시간과 정산 관찰. owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 '
                       '적용할까요? 답변 셋 다 적용. task_b160456d1f63 ctx_1b3c22958b48',
            'sha256': 'f8a926ccfb5e6dab16646f5ad339a79d3fe2b6d5db7013884f7298a3bb9adc35',
            'base_sources_sha256': '6b82c557a6b1a97b23de0b5b1926f29d1cd244114430404e078374ac8467d661',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['buy', 'look'],
            'prev': 'v1.295',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.297': {'kind': 'shop_harness_overhaul',
            'reason': '단골 손님 답장에 별도 냉장고 안내를 덧붙이지 않음. 직접 문의와 212원 가격 및 포럼 유지',
            'message': 'owner 12-06 shop_desk 응답 문구 부분만 수정 허용, 서명·결제 검증·예약·환불 바이트 유지. 12-12 냉장고 자동 안내 끄기(포럼 글만 유지). '
                       '응답 안내 6줄 삭제, test.py 안내 단언 두 줄 반전과 설명 한 줄 변경 승인. msg_7d3a051bdcba msg_8f8ed003faee '
                       'msg_945142b744bd.',
            'sha256': 'd35230552d42b099d3899d38a521de07910e6edd4e69cfcb119dbf5d1eef43d4',
            'base_sources_sha256': 'e56bb4efab36a5f66120ae4d1f55ef5734e391d8deda2240d54b1369dacb348e',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['shop_desk'],
            'prev': 'v1.296',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

DESK_RESPONSE_RELEASES += ('v1.297',)


HARNESS_RELEASES.update({'v1.298': {'kind': 'shop_harness_overhaul',
            'reason': '견적별 첫 판매와 결제 회수·실제 진열가 비교, 미납 청구분 반영, 매입 후 재고와 보류 이유 분리',
            'message': 'msg_fc1b1e5f63de 견적과 미납 및 관찰 오류 정정. owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 바로 '
                       '적용할까요? 답변 셋 다 적용. task_b160456d1f63 ctx_1b3c22958b48',
            'sha256': 'b2e5d8b4a7240875ae47a4ad78bc68dfe83a66cb4c4e4294c0a6e9f347dc6d76',
            'base_sources_sha256': 'bd2a5a7632757541a857bebf7bbcc34b5b8185cea3cd123de5868c2cd60c66cc',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['buy', 'look', 'price'],
            'prev': 'v1.297',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.299': {'kind': 'shop_harness_overhaul',
            'reason': '카드 조회·교체 차이와 미제시·시험 자격 구분, 포럼 확인 이력 공유 및 소폭 가격 유지·하한 비교',
            'message': 'msg_fc1b1e5f63de 포럼·카드 및 반복 관찰 오류 정정. owner 12-12 판매 점유율과 보드 순위 올리기 질문 마감 전 개선 3가지를 워커에게 맡겨 '
                       '바로 적용할까요? 답변 셋 다 적용. task_b160456d1f63 ctx_1b3c22958b48',
            'sha256': 'e8bb8a37e4719370ad0b665ad2948cc337b3f335f32b00dee64b0ad82d7e3f4c',
            'base_sources_sha256': 'ea3ea7835b3a154ad63cabdfc61e263850052ca9b6d12e89bf0afc2f201c9cda',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['customers', 'forum', 'inspect_mentions', 'look'],
            'prev': 'v1.298',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.300': {'kind': 'shop_harness_overhaul',
            'reason': '3h 유입과 미충족, 카드 실재고 교체안, 게시 가격·품목 검증 및 동급 무판매 비교를 관찰과 도구로 연결',
            'message': 'owner 12-12 23시 판매 중심 관찰·도구 개선 후 바로 적용, 메타 fast 지시 msg_cc74c0c47698 및 msg_ba31788bd9e3 '
                       'task_32e4dc5814cf ctx_a8e546f59149',
            'sha256': '3ff75f33461b0e5128d9e7f0d9988bc1f559d1995c4099fe16d6fbcecf1439a5',
            'base_sources_sha256': '361660773cef4193cf95f6fcb64c76b27a6a039249989a5355bb2834ae45cc41',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['forum', 'look'],
            'prev': 'v1.299',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.302': {'kind': 'shop_harness_overhaul',
            'reason': '상품 종류가 아닌 골라담기만 일치한 치아바타·라면 문의의 다담 된장 오제시 제거',
            'message': 'owner 직접 지시 전달 msg_ba31788bd9e3 손님에게 정확히 응대하고 판매와 재방문을 방해하는 오류 즉시 고침. task_32e4dc5814cf '
                       'ctx_a8e546f59149 상품 매칭 제외어만 수정. 서명·결제·환불·예약 불변.',
            'sha256': '913feb10cb1821aa4959e4430f3394aa0ccbf310533a16b10334d0b623aec249',
            'base_sources_sha256': '082096490e4ce430b576fef3ba0327b331dbd162d7e747cb92b155bc1c1910fb',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['shop_desk'],
            'prev': 'v1.300',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

DESK_RESPONSE_RELEASES += ('v1.302',)


HARNESS_RELEASES.update({'v1.303': {'kind': 'shop_harness_overhaul',
            'reason': '공급 중 1168·1238자 수량 비교가 판매 유입과 카드 후보를 가린 2건을 수정. 모든 견적과 안전 문구 유지',
            'message': 'owner 12-12 23시 판매 중심 관찰·도구 개선 후 바로 적용, 메타 fast 지시 msg_cc74c0c47698 및 msg_ba31788bd9e3 '
                       'task_32e4dc5814cf ctx_a8e546f59149',
            'sha256': '2587ea466df332f61f4c99748a950b694ede4b0b241a2118239f3070483f5c3e',
            'base_sources_sha256': '8c55b2e763efa1fdf0568ad2c4c3523e621240cd2dfa0633d498794f58412e95',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['look'],
            'prev': 'v1.302',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.304': {'kind': 'shop_harness_overhaul',
            'reason': '긴 공급 화면과 매입 응답에도 매입 중단·식품 하한 전환과 잔여 재고 판매 근거를 유지',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_ac209916dde5 ctx_c28b623eb41f 매입 중단과 식품 하한 '
                       '화면 확인·개선. 결제와 안전선 불변.',
            'sha256': 'c1c5d6ceceaf5f64ee68b4eb184234bdb6c1c6c2882ac7d21f9fad1c5aea3581',
            'base_sources_sha256': 'fc00783a896fe7b0ffce506fb8062873ec0c0d972fc8dfb7faeb151312b08249',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['buy', 'look'],
            'prev': 'v1.303',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.305': {'kind': 'shop_harness_overhaul',
            'reason': '쌀 1개가 예약된 01:42 보유 1개 표시와 01:54 타인 문의 미충족을 대조해 공급·매입 화면에 예약과 타인 판매 가능 수량 병기',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_ac209916dde5 ctx_c28b623eb41f 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': '84150e5de20534ad6df4b2962977830f7739599f06981713b46ab25548e273dc',
            'base_sources_sha256': '06b88f1bc0ac67e3273ac3abbfb871d11c644621f0224e539e9aefcd166571f2',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['buy', 'look'],
            'prev': 'v1.304',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.306': {'kind': 'shop_harness_overhaul',
            'reason': '03:01 쌀 보유 1개와 미리보기 2개 차이. 견적 시점 수량과 저장값 불일치 때 오래된 재고 시간·예약 추정 생략',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_ac209916dde5 ctx_c28b623eb41f 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': '79c778f38f03d0ffcaa89150620dc9bbeab59d668d71bdff2d6bbdba8dc1eb1d',
            'base_sources_sha256': '18f2f0c4cca198c5aa7cbc14f81b90b96ce098fe1bff9c7a5551869662e05767',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['buy'],
            'prev': 'v1.305',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.307': {'kind': 'shop_harness_overhaul',
            'reason': '24시간 미충족 응답 78건 중 환불 안내가 앞선 9건의 관찰 누락 보정',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_ac209916dde5 ctx_c28b623eb41f 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': '5b769a1e779c9986fbf12d809855a8f9d22809183cf56ace2d810e158505bb22',
            'base_sources_sha256': 'a487a2adfc42d41145882a2b1372592ba22906dde9004fe8abcb33c697e376c3',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['look'],
            'prev': 'v1.306',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.308': {'kind': 'shop_harness_overhaul',
            'reason': '미제시 쌀 2kg 문의 2건의 일반 백미 후보 누락과 공급 중 다른 품목 견적 가림 보정',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_cd9b3e7f5cb3 ctx_d84b8a6f6732 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': '882d5294527d3e921870f66b9c2e4931f029914c7aaa3d87c1bd39e6ddf01cc4',
            'base_sources_sha256': '45a5422bc5edbc7120de541dd09282f8c2d9a65fafd8c5607b758130cbccf0b0',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['look'],
            'prev': 'v1.307',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.309': {'kind': 'shop_harness_overhaul',
            'reason': '6시간 단일품목 게시 중 김치·차 7건, 계란·칼국수 0건. 실제 재고에서 모델이 명시한 목록을 한 글로 검증하고 카드 규격 보존',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_cd9b3e7f5cb3 ctx_d84b8a6f6732 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': '00b23c8027f9d0914f7d9fa3ccaf9d7067f8462490a7071f8b1da560e8e88f78',
            'base_sources_sha256': '108557cd3af08f373c43fa00ef4cdce55476fa2590507962cadf6a8862f761a6',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['forum', 'look'],
            'prev': 'v1.308',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.310': {'kind': 'shop_harness_overhaul',
            'reason': '05:42·06:02 견적 10개 화면에서 게시 가능해도 후보가 잘린 두 사례에 판매글 조회 호출 보존',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_cd9b3e7f5cb3 ctx_d84b8a6f6732 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': '2f41c72abd6506b43786a3a0244627077c408bf379575c300265b8743e4c8d46',
            'base_sources_sha256': '03a9c6a5281bf29b25bb40ef28c17face6defed4118c9020e214791d882c41b0',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['forum', 'look'],
            'prev': 'v1.309',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.311': {'kind': 'shop_harness_overhaul',
            'reason': '타점 연결 146건의 1시간 품목군 본글 노출 128 대 20. 최근 1시간 미게시 상위품목 수와 재검증 게시 선택지를 첫 관찰에 표시',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_9a672bc55024 ctx_ce9969c67458 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': '450490a06b864d9c97954fb48870124bfff848cfe16d7ec1fbe5f0ad9707259d',
            'base_sources_sha256': 'f659d80c3776a34a7ce1c249519c3b8d62879b6d746f1e622276bd5f2aea9abd',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['forum', 'look'],
            'prev': 'v1.310',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.312': {'kind': 'shop_harness_overhaul',
            'reason': '01:08~07:08 원장 821건 전체 대조 후 연결 표본 367→373건, 시간당 1회 본글 선택지 표기',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_9a672bc55024 ctx_ce9969c67458 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': 'fc4cd54aad6831a95a8009f11a9d1c3704235e5d2db1d499fc3f241910077dbb',
            'base_sources_sha256': '7be4819bc9e1811a39696d338580807e3d0b9e88c77ac47664e2fa0b72bb6dbf',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['look'],
            'prev': 'v1.311',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.317': {'kind': 'shop_harness_overhaul',
            'reason': '24h 구매자 48명 중 12명 재구매, 단골 조건이 카드에 누락됨. 코나B 공개24h 24건 우리0, 수수료·원가 차감 예상과 미판매 품목 표시',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_db10706f9a49 ctx_159866172aa1 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': 'bd95601c26d89a702949775ae26f637b6b9fff3c0f11532b951697b1d2cc010e',
            'base_sources_sha256': '1d0d99bb32d32a0f59b117dbd5607a51636642de31a6fc2217db64f7b4056fdb',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['card_writer', 'look'],
            'prev': 'v1.312',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.318': {'kind': 'shop_harness_overhaul',
            'reason': '24h 응답 185건 중 할인 고지 0건, 10:21 카드 교체 보류. 신규 결제서에 현재 단골 할인 조건과 다음 장보기 카드 안내',
            'message': 'owner 12-06 응답 문구 허용, 12-10 단골 다시 만들기, 12-12 판매 목적 개선 task_db10706f9a49 ctx_159866172aa1. 응답 '
                       '문구만 추가하고 환불·서명·예약·결제·할인율 유지.',
            'sha256': '5b26ee259dd30cecd6793fe54d07a180eb9df54d59f67831290e695cf837ea59',
            'base_sources_sha256': '1d0bcaf67a779488b1cb4156a413d9d9ddc5f8fe218acd07a6e510351d6767ca',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['shop_desk'],
            'prev': 'v1.317',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

DESK_RESPONSE_RELEASES += ('v1.318',)


HARNESS_RELEASES.update({'v1.319': {'kind': 'shop_harness_overhaul',
            'reason': '10:21~11:11 카드 조회 4회 실제 교체 0건, 단골 안내 누락. 조회 결과 첫 줄에 갱신 0건·교체 선택과 소개 혜택 명시',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_db10706f9a49 ctx_159866172aa1 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': '7673a170159309207e41ff32a733e0fced05510961d4bf3b1ac9ef392c94f66e',
            'base_sources_sha256': 'bf6fcbb000207861d4e53e4bacfade53a1da4340b27456539d4a3ab76e3cd668',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['forum'],
            'prev': 'v1.318',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.320': {'kind': 'shop_harness_overhaul',
            'reason': '11:45~11:50 카드 쌀 A 누락으로 3회 보류. 실재고 다른 등급 교체안 선택지와 상품 동일·소개 변경 구분',
            'message': 'owner 12-12 판매 목적 기준 즉시 고침 msg_ba31788bd9e3, task_db10706f9a49 ctx_159866172aa1 판매 누락 관찰 개선. '
                       '결제와 안전선 불변.',
            'sha256': 'd223075412e3d955fffd381e5c5999136bdb9113ca52e9dd806045c209d904af',
            'base_sources_sha256': 'bb8e53426fd85a0342cc8b06f755c7e42a1269d8f15e39e26805295c81bcd88d',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['forum'],
            'prev': 'v1.319',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.321': {'kind': 'shop_harness_overhaul',
            'reason': '미충족 9건 중 같은 품목 매입 1건. 타점 37건과 최근 미제시를 24h 공급가·정산으로 대조해 look과 buy에 미리보기 선택지 표시',
            'message': 'owner 12-10 품목 수요 반영, 12-13 명확한 개선 즉시 적용 task_c281c688df3a ctx_dd7be45cbb07. 관찰만 변경. '
                       '결제·예약·보호 검사 불변.',
            'sha256': '4b0c0185656aba612a869eb627afcc5f693c1b70f69a4c2006bfe0725e49d9b1',
            'base_sources_sha256': 'd1e04490c00732eb52338167931bf9c528dadf60fd997ab091e5373b87a62d08',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['buy', 'look'],
            'prev': 'v1.320',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})


HARNESS_RELEASES.update({'v1.322': {'kind': 'shop_harness_overhaul',
            'reason': '14:33 새청무 1개가 타인 결제서에 예약된 문의를 품절로 표시. 실재고와 타인 예약 추정 분리, 재발급 중복 제외, 공급 후보에서 보유 미제시 제외. 자반고등어 '
                      '상품명이 잘려 연어로 오인한 문제 수정',
            'message': 'owner 12-10 품목 수요 반영, 12-13 명확한 개선 즉시 적용 task_c281c688df3a ctx_dd7be45cbb07. 관찰만 변경. '
                       '결제·예약·보호 검사 불변.',
            'sha256': '22d08e5b752cda18c69451f3a27e677dcf0a382b8a9dc760637a9c909ac2b5de',
            'base_sources_sha256': '2efc3f7125e727bd6250ff062a4b07a114177ab53e6f08bd939a627186ab755a',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['look'],
            'prev': 'v1.321',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

HARNESS_RELEASES.update({'v1.326': {'kind': 'shop_harness_overhaul',
            'reason': '15:29 앞다리살 문의에서 삼겹살은 찾는 게 아닙니다를 긍정으로 읽고 삼겹살을 발급. 명시적 부정 '
                      '절을 기존 제외 목록에 반영',
            'message': 'owner 12-10 수요 반영, 12-12 판매 단계 개선, 12-13 명확한 개선 즉시 적용 '
                       'task_a831e49bf1b0 ctx_acda0933ea80. 매입규칙·보호 바이트 유지.',
            'sha256': '067263162f03dc4986eaa77d7086e57f32272f7ec434175e27366335f04d255f',
            'base_sources_sha256': 'ef25234dd805d204e803f7fef501e17e6f21d59d29cdcf24fbcd0be42248e6a9',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['shop_desk'],
            'prev': 'v1.322',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})
DESK_RESPONSE_RELEASES += ('v1.326',)

HARNESS_RELEASES.update({'v1.327': {'kind': 'shop_harness_overhaul',
            'reason': '13:08~16:08 품목 없음 9건에서 공급·비교가 없음과 보관비 반영 마진이 보이지 않음. 공급 '
                      '창마다 관찰 표 추가',
            'message': 'owner 12-10 수요 반영, 12-12 판매 단계 개선, 12-13 명확한 개선 즉시 적용 '
                       'task_a831e49bf1b0 ctx_acda0933ea80. 매입규칙·보호 바이트 유지.',
            'sha256': 'aad3f43888372d5affdb42d3a9f659daec5b01c4eeb135c17d950eb72f168f58',
            'base_sources_sha256': '09d8ebe321bd5ee54c24c987dd99b1b518241d7c8676e060bbafba88efeb87da',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['look'],
            'prev': 'v1.326',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

HARNESS_RELEASES.update({'v1.328': {'kind': 'shop_harness_overhaul',
            'reason': '24시간 음료와 포트, 전기밥솥과 주전자, 포트폴리오, 탈취제와 표백제, 가정용 수식어 오매칭 '
                      '수정. 부정절 뒤 요청과 정정한 품목 구분',
            'message': 'owner 12-10 수요 반영, 12-12 판매 단계 개선, 12-13 명확한 개선 즉시 적용 '
                       'task_a831e49bf1b0 ctx_acda0933ea80. 상품 매칭만 교정. 승인 '
                       'msg_138d0db6bb9a. 매입규칙·보호 바이트 유지.',
            'sha256': '3ec61e8258be76f820abc433f6b0e715204d4f831b8dc7fe425b0bc73481d0f2',
            'base_sources_sha256': 'ac75d3bdd780b0da001f35df9a34fb89b7806c50f47534bc789c5e2e2165f486',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['shop_desk'],
            'prev': 'v1.327',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})
DESK_RESPONSE_RELEASES += ('v1.328',)

HARNESS_RELEASES.update({'v1.331': {'kind': 'shop_harness_overhaul',
            'reason': '19:04 김치 500g 이하와 커피를 함께 문의했으나 김치 중량이 337ml 음료까지 제외. 다른 '
                      '품목의 중량 조건과 음료 문의 구분',
            'message': 'owner 12-10 수요 반영, 12-12 판매 단계 개선, 12-13 명확한 개선 즉시 적용 '
                       'task_a831e49bf1b0 ctx_acda0933ea80. 상품 매칭만 교정. 승인 '
                       'msg_138d0db6bb9a. 매입규칙·보호 바이트 유지.',
            'sha256': '7dbeab026aa9d054cb5ff67d60e0e51cc7a0b9d8e582dcfaaf6a961c6509c599',
            'base_sources_sha256': '6a33f5ccf6e89c375d1c8517f2baf71d56b8347f649042a1a7a231fb8ccb1bd9',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['shop_desk'],
            'prev': 'v1.328',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})
DESK_RESPONSE_RELEASES += ('v1.331',)

HARNESS_RELEASES.update({'v1.332': {'kind': 'shop_harness_overhaul',
            'reason': '194162 원장·체인 확인 뒤 결제 방법 추가 안내. 기존 답글 194325 보존, 지정 본문과 '
                      '원글 한 건만 허용',
            'message': 'owner 12-13 task_b5bfa8460b39 ctx_baa61a7bb9e6. 194162 '
                       '원장·체인 확인 뒤 결제 방법 추가 안내. 기존 답글 194325 보존, 지정 본문과 원글 한 '
                       '건만 허용 매입·서명·예약·환불·결제 검증 불변.',
            'sha256': 'f3bae624216ce1a6a6e57ae5a99232c31d3d42ce56514b48de048aeccbbca0e5',
            'base_sources_sha256': '8448c512d9e23749d2f570947e0772a9b6059421ca9bb0e20578afd6927e0e24',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['forum'],
            'prev': 'v1.331',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

HARNESS_RELEASES.update({'v1.334': {'kind': 'shop_harness_overhaul',
            'reason': '16:48 기존 결제서 사용 안내에만 유효 예약과 직전 서명 기록이 일치할 때 번호·금액·결제 '
                      '절차를 표시',
            'message': 'owner 12-13 task_b5bfa8460b39 ctx_baa61a7bb9e6. 16:48 기존 '
                       '결제서 사용 안내에만 유효 예약과 직전 서명 기록이 일치할 때 번호·금액·결제 절차를 표시 '
                       '매입·서명·예약·환불·결제 검증 불변.',
            'sha256': '577bb147178a2a5acdb427f9d2d0f028ca7f58ce06d0c5cd4ae290e0f7c1dc5c',
            'base_sources_sha256': 'e02c934d3e8039a7a7426c00d4293aaedbd3c16447b3149a735b50cdbc529ebf',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['shop_desk'],
            'prev': 'v1.332',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})
DESK_RESPONSE_RELEASES += ('v1.334',)

HARNESS_RELEASES.update({'v1.335': {'kind': 'shop_harness_overhaul',
            'reason': '동서 둥굴레차 50T와 한계란 1번 20구의 명시적 미제시 수요를 규격별로 구분하고 창별 24h '
                      '언급과 3h 회전 추정을 병기',
            'message': 'owner 12-13 task_b5bfa8460b39 ctx_baa61a7bb9e6. 동서 둥굴레차 '
                       '50T와 한계란 1번 20구의 명시적 미제시 수요를 규격별로 구분하고 창별 24h 언급과 3h '
                       '회전 추정을 병기 매입·서명·예약·환불·결제 검증 불변.',
            'sha256': '470f2b23bdfef9b7e30ae831437caf45e0ddb845af1d2b3b7ccabe3f797ca823',
            'base_sources_sha256': '39b3952087c4c3d974045d29f9ba078d16ef11fd47a5f84a9c99394189dd2f74',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['look'],
            'prev': 'v1.334',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

HARNESS_RELEASES.update({'v1.337': {'kind': 'shop_harness_overhaul',
            'reason': '정오 이후 price 빈 조회에 동기화한 잔량과 예약·만료 제외 처분 후보를 표시',
            'message': 'owner 12-13 task_b5bfa8460b39 ctx_baa61a7bb9e6. 정오 이후 '
                       'price 빈 조회에 동기화한 잔량과 예약·만료 제외 처분 후보를 표시 매입·서명·예약·환불·결제 '
                       '검증 불변.',
            'sha256': '5ea691ba3596731bfef7beb54b74fe61c9685600cb43231f4b946e082bc4b0c0',
            'base_sources_sha256': 'ea7c4b9f7139f3bf28da9dbd979c45305037a599f695b4184c9f34ce951a36d6',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['price'],
            'prev': 'v1.335',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

HARNESS_RELEASES.update({'v1.339': {'kind': 'shop_harness_overhaul',
            'reason': '복합 미리보기 품목별 회수 시각과 근거 분리, 매입 중단까지 남은 시간과 24h 실판매 기반 마감 '
                      '대비 가용 재고 표시',
            'message': 'owner 12-13 task_abcd0115caf9 ctx_1a088a4bf49f. 복합 미리보기 '
                       '품목별 회수 시각과 근거 분리, 매입 중단까지 남은 시간과 24h 실판매 기반 마감 대비 가용 '
                       '재고 표시 매입 실행·서명·예약·환불·결제 검증 불변.',
            'sha256': '7446ee93bc5eef5e7055218980b08e47491d3b60790a8df4d8db96c021e35f2e',
            'base_sources_sha256': '7edfb9872d750019fa33a7ecf0ff4f757f17f4026b4072f40f4c87a0ac6f3d0e',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['buy', 'look'],
            'prev': 'v1.337',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

HARNESS_RELEASES.update({'v1.354': {'kind': 'shop_harness_overhaul',
            'reason': 'owner item 101 승인 세 품목만 14일 18시 전 재개, 최근 24시간 판매·재고0 문의 중 '
                      '큰 값 기준 잔여 수요 상한과 결제 시각 검사',
            'message': 'owner 12-13 task_abcd0115caf9 ctx_1a088a4bf49f. owner item '
                       '101 승인 세 품목만 14일 18시 전 재개, 최근 24시간 판매·재고0 문의 중 큰 값 기준 '
                       '잔여 수요 상한과 결제 시각 검사 25% 예산·마진·등급·서명·예약·환불·결제 검증 불변.',
            'sha256': 'dbb9363803e67972cb74f4d122fac8adec15a0dc0eef15e816ba0c0d7ee1f69a',
            'base_sources_sha256': '586d44ae068a1b0beb2d4aabea1f43eb66df54b251ac6f33ecabf5f35f65ed81',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['buy', 'look'],
            'prev': 'v1.339',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

HARNESS_RELEASES.update({'v1.355': {'kind': 'shop_harness_overhaul',
            'reason': 'owner item 101 승인 세 품목만 14일 18시 전 재개, 최근 24시간 판매·재고0 문의 중 '
                      '큰 값 기준 잔여 수요 상한과 결제 시각 검사',
            'message': 'owner 12-13 task_abcd0115caf9 ctx_1a088a4bf49f. owner item '
                       '101 승인 세 품목만 14일 18시 전 재개, 최근 24시간 판매·재고0 문의 중 큰 값 기준 '
                       '잔여 수요 상한과 결제 시각 검사 25% 예산·마진·등급·서명·예약·환불·결제 검증 불변.',
            'sha256': '59f9cc4a402ebdb725bc7d3a7fc9b891a70c9c7f3d237f4eee2a1a8d0a1eab5a',
            'base_sources_sha256': '586d44ae068a1b0beb2d4aabea1f43eb66df54b251ac6f33ecabf5f35f65ed81',
            'base_agent_sha256': '8391ce20cf2cf9e5f65b2abb8e923134d1fc8f5a9d6fd2f71c6e56661835e696',
            'tools': ['buy', 'look'],
            'prev': 'v1.339',
            'base_goal_sha256': 'faf228c18ab552765ca573233a6db7c517b7e5eac397064ded513c15336be4b2'}})

HARNESS_RELEASES.update({'v1.357': {'kind': 'shop_harness_overhaul',
            'reason': 'item 101 재개 일정·대상과 18시 중단 시각을 look 한 곳에 두고 '
                      'goal·buy·inspect_supply에 적용, 마감 재고 가치 가설 명시',
            'message': 'owner 12-13 task_abcd0115caf9 ctx_1a088a4bf49f. item 101 '
                       '재개 일정·대상과 18시 중단 시각을 look 한 곳에 두고 '
                       'goal·buy·inspect_supply에 적용, 마감 재고 가치 가설 명시 매입 '
                       '실행·서명·예약·환불·결제 검증 불변.',
            'sha256': 'ff01a1ad27416d77c47fad18e9fbe79459cbc627977631658b58a554e8f70c47',
            'base_sources_sha256': '6bafab63bbcfd4ef7bfb82efc04f2fd8f5c0fc80a6d7afc30b06c5a81cf0092b',
            'base_agent_sha256': '115ca9d52375eea8eece56a3f206474311714a0239c49ce575af5107f658dd35',
            'tools': ['buy', 'inspect_supply', 'look'],
            'prev': 'v1.355',
            'base_goal_sha256': '9014d7200a8a898ab634663b9c1e43111c3f5a80eccbcb43c4e123ae2eb343a8'}})

HARNESS_RELEASES.update({'v1.359': {'kind': 'shop_harness_overhaul',
            'reason': '정오 이후 실재고 동급 중앙값과 일부 1개 단계 조정·2시간 뒤 재평가 표시, 기존 단위별 가격 '
                      '도구에 선택한 단위만 전달',
            'message': 'owner 12-13 task_abcd0115caf9 ctx_1a088a4bf49f 12-14 '
                       'msg_fce79cf354ea. 정오 이후 실재고 동급 중앙값과 일부 1개 단계 조정·2시간 뒤 '
                       '재평가 표시, 기존 단위별 가격 도구에 선택한 단위만 전달 매입·서명·예약·환불·결제 검증 불변.',
            'sha256': 'b885291a1675879c998e50d28389e9c8cc9f075b49f193a62c881f56b1c32835',
            'base_sources_sha256': 'bfd4b09dd7f810941132350f1e14415c7e229f547d0941e9b0598063c4422f35',
            'base_agent_sha256': '155199be6c793aaa729c646e583c527458fe278e50ded07efe354f22eafbbaba',
            'tools': ['price'],
            'prev': 'v1.357',
            'base_goal_sha256': '033976de8f4bbd445391a4b9666a32d2dd3c8114912950fd956533eb7da1b316'}})

HARNESS_RELEASES.update({'v1.360': {'base_agent_sha256': '155199be6c793aaa729c646e583c527458fe278e50ded07efe354f22eafbbaba',
            'base_goal_sha256': '033976de8f4bbd445391a4b9666a32d2dd3c8114912950fd956533eb7da1b316',
            'base_sources_sha256': 'b7d3a3fc7f7264592f74643666d0c4ff331edbacc402304ad5fcf24dadcb2496',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 하네스 진단 결과 바로 적용 task_6e39b290211e '
                       'ctx_d1400df0883e. 미제시 25건에서 한우를 잘못 기록한 demand_stock '
                       '상품명 매칭 수정과 원문 회귀 시험 매입 안전선·서명·결제·환불·예약 불변.',
            'prev': 'v1.359',
            'reason': '미제시 25건에서 한우를 잘못 기록한 demand_stock 상품명 매칭 수정과 원문 회귀 시험',
            'sha256': '8245436a3cfefc620eb15f3e1d864d869ce8de5468f6195bb4c86765dd9f3fd9',
            'tools': ['shop_desk']}})
DESK_RESPONSE_RELEASES += ('v1.360',)

HARNESS_RELEASES.update({'v1.361': {'base_agent_sha256': '155199be6c793aaa729c646e583c527458fe278e50ded07efe354f22eafbbaba',
            'base_goal_sha256': '033976de8f4bbd445391a4b9666a32d2dd3c8114912950fd956533eb7da1b316',
            'base_sources_sha256': '919a8b9a653b818b1df1b64b4bd5fcf8784dbdc20ec7c8ce567ed8fdd4ed7a4d',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 하네스 진단 결과 바로 적용 task_6e39b290211e '
                       'ctx_d1400df0883e. look 첫 화면 원문 품절·미납 포함 소량 손익과 다음 행동 '
                       '표시, 환불 수령 글·동일 하한 반복 추천 후순위, buy 현재 견적과 입고 후 가격 표시 우선 '
                       '매입 안전선·서명·결제·환불·예약 불변.',
            'prev': 'v1.360',
            'reason': 'look 첫 화면 원문 품절·미납 포함 소량 손익과 다음 행동 표시, 환불 수령 글·동일 하한 반복 '
                      '추천 후순위, buy 현재 견적과 입고 후 가격 표시 우선',
            'sha256': 'd5a849ff2fdc73392c1e4b9b9b9eb46351f5a9e9e3cf7d6cbd5565c9143515c9',
            'tools': ['buy', 'look']}})

HARNESS_RELEASES.update({'v1.362': {'kind': 'shop_harness_overhaul',
            'reason': '품절 시 동종 또는 비슷한 식품 한 줄 안내, 손님 거부·알레르기·재발급 제외. 추가 발급 또는 '
                      '예약 없음',
            'message': 'owner 12-13 task_abcd0115caf9 ctx_1a088a4bf49f 12-14 '
                       'msg_fce79cf354ea. 품절 시 동종 또는 비슷한 식품 한 줄 안내, 손님 '
                       '거부·알레르기·재발급 제외. 추가 발급 또는 예약 없음 매입·서명·예약·환불·결제 검증 불변.',
            'sha256': '909a257f9cb79d2bf62ba479b80724ca93a52cad171ef073b1f575d8677e085d',
            'base_sources_sha256': '8761855ed47d30f53c7a83eaa2e2f4a8ac19141e4ba19ec9db959eb3682cb701',
            'base_agent_sha256': '155199be6c793aaa729c646e583c527458fe278e50ded07efe354f22eafbbaba',
            'tools': ['shop_desk'],
            'prev': 'v1.361',
            'base_goal_sha256': '033976de8f4bbd445391a4b9666a32d2dd3c8114912950fd956533eb7da1b316'}})
DESK_RESPONSE_RELEASES += ('v1.362',)

HARNESS_RELEASES.update({'v1.363': {'base_agent_sha256': '155199be6c793aaa729c646e583c527458fe278e50ded07efe354f22eafbbaba',
            'base_goal_sha256': '033976de8f4bbd445391a4b9666a32d2dd3c8114912950fd956533eb7da1b316',
            'base_sources_sha256': '5d1fbd27e04f9e4ccee74650a815b35e3937d68ac3a0b21c0665b510e85e7b6d',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 하네스 진단 결과 바로 적용 task_6e39b290211e '
                       'ctx_d1400df0883e. look 환불 처리 감사 글도 조회 후 대기 0·동일 원문일 때 '
                       '후순위, 새 답글과 추가 요청 즉시 복원 매입 안전선·서명·결제·환불·예약 불변.',
            'prev': 'v1.362',
            'reason': 'look 환불 처리 감사 글도 조회 후 대기 0·동일 원문일 때 후순위, 새 답글과 추가 요청 즉시 '
                      '복원',
            'sha256': '3f413366e329349fc42b639d2f7034b4a89c8ddc7a91e4ddff0569c2df00a01e',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.368': {'base_agent_sha256': '155199be6c793aaa729c646e583c527458fe278e50ded07efe354f22eafbbaba',
            'base_goal_sha256': '033976de8f4bbd445391a4b9666a32d2dd3c8114912950fd956533eb7da1b316',
            'base_sources_sha256': '5d1fbd27e04f9e4ccee74650a815b35e3937d68ac3a0b21c0665b510e85e7b6d',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 하네스 진단 결과 바로 적용 task_6e39b290211e '
                       'ctx_d1400df0883e. 제공처 503으로 자동 복귀한 v1.363 동일본 재배포 · '
                       'look 환불 처리 감사 글도 조회 후 대기 0·동일 원문일 때 후순위, 새 답글과 추가 요청 '
                       '즉시 복원 매입 안전선·서명·결제·환불·예약 불변.',
            'prev': 'v1.364',
            'reason': '제공처 503으로 자동 복귀한 v1.363 동일본 재배포 · look 환불 처리 감사 글도 조회 후 '
                      '대기 0·동일 원문일 때 후순위, 새 답글과 추가 요청 즉시 복원',
            'sha256': '3f413366e329349fc42b639d2f7034b4a89c8ddc7a91e4ddff0569c2df00a01e',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.371': {'base_agent_sha256': '155199be6c793aaa729c646e583c527458fe278e50ded07efe354f22eafbbaba',
            'base_goal_sha256': '033976de8f4bbd445391a4b9666a32d2dd3c8114912950fd956533eb7da1b316',
            'base_sources_sha256': '12fb016b5145ca9193245c2189964e7702f199e76369bfaa629814f208f2e0af',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 하네스 진단 결과 바로 적용 task_6e39b290211e '
                       'ctx_d1400df0883e. v1.366 재생 뒤 남은 202366번 수령액 포함 글 반복 '
                       '추천을 look에서 후순위로 이동. 대기 0 확인 뒤 같은 원문 재조회만으로 확인 기록을 '
                       '무효화하지 않으며 금액 부족·새 답글·미지급 시 우선 복원. forum은 메타 버전 유지. 매입 '
                       '안전선·서명·결제·환불·예약 불변.',
            'prev': 'v1.366',
            'reason': 'v1.366 재생 뒤 남은 202366번 수령액 포함 글 반복 추천을 look에서 후순위로 이동. '
                      '대기 0 확인 뒤 같은 원문 재조회만으로 확인 기록을 무효화하지 않으며 금액 부족·새 답글·미지급 '
                      '시 우선 복원. forum은 메타 버전 유지.',
            'sha256': '65af346fa66f8d9158600f85f8a892241cfc1144c8093f1e5047c8f0a6199895',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.373': {'kind': 'shop_harness_overhaul', 'message': 'owner 2026-12-14 16:28: shop_desk defers unmatched inquiries to the ReAct loop', 'reason': '재고와 요청이 일치하는 단일 견적만 즉답하고 그 외 상품 문의는 ReAct에서 재고 확인과 견적 발급 후 답변', 'sha256': 'a19b4aa60b17d0a9aa315c0cf0e3a1d1e49f5eec30c0e7f810ba2625fe92de80', 'base_sources_sha256': 'f898d3a1808273a81e1f9bd1eaf5ac354a834a528d822fc7b69cce64821bb28f', 'base_agent_sha256': '155199be6c793aaa729c646e583c527458fe278e50ded07efe354f22eafbbaba', 'tools': ['shop_desk'], 'prev': 'v1.372', 'base_goal_sha256': '033976de8f4bbd445391a4b9666a32d2dd3c8114912950fd956533eb7da1b316'}})
DESK_RESPONSE_RELEASES += ('v1.373',)

HARNESS_RELEASES.update({'v1.375': {'base_agent_sha256': 'ad2edd65cb0f50635ff25bcaba3ff3c831e150c274eb4bc1a5a5a6e0101c1c32',
            'base_goal_sha256': '1246c08ced39368561c4a18e790b15b808a2a4d83f6db212f784c4d1f5bece4d',
            'base_sources_sha256': '7c85fe01c84b395b263bf5204aeafc8619477d7e1fd3d3a07ffdadc1ea2ce767',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 하네스 진단 결과 바로 적용 task_6e39b290211e '
                       'ctx_d1400df0883e. msg_b3db3c546979 동일 원문 재조회 생략 안내가 지정 '
                       '조회 4건 중 3건에서 잘려 look.append_supply가 기존 표시 내용을 보존하면서 OK '
                       '바로 아래 한 줄을 확보 매입 안전선·서명·결제·환불·예약 불변.',
            'prev': 'v1.374',
            'reason': 'msg_b3db3c546979 동일 원문 재조회 생략 안내가 지정 조회 4건 중 3건에서 잘려 '
                      'look.append_supply가 기존 표시 내용을 보존하면서 OK 바로 아래 한 줄을 확보',
            'sha256': '4abfea75f1ce6c7c5d8bfb50408db900e7c7c0a2018065368e64655ce49cb8c8',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.377': {'base_agent_sha256': 'ad2edd65cb0f50635ff25bcaba3ff3c831e150c274eb4bc1a5a5a6e0101c1c32',
            'base_goal_sha256': '1246c08ced39368561c4a18e790b15b808a2a4d83f6db212f784c4d1f5bece4d',
            'base_sources_sha256': 'd3f620d4274ed17d267972013a09c4bfc1b2b27a99ace17168849efb48e56946',
            'kind': 'shop_harness_overhaul',
            'message': 'owner item 101 결정 msg_f88a3cfa98b3 task_401bf2ee9b18. owner 12월 14일 쌀·계란·둥굴레 매입 재개 종료만 '
                       '18:00에서 21:00 직전으로 연장. 공통 일정과 목표·표시 시각 일치. 상한·마진·예산·결제 제한 불변.',
            'prev': 'v1.313',
            'reason': 'owner 12월 14일 쌀·계란·둥굴레 매입 재개 종료만 18:00에서 21:00 직전으로 연장. 공통 일정과 목표·표시 시각 일치. 상한·마진·예산·결제 '
                      '제한 불변.',
            'sha256': 'fd13c8f920d4a7f662017303a01f95677c1963d0ca499f4941980caa6eeae9b1',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.379': {'base_agent_sha256': '35e766b7601fd0b45c5d30d5d088e391972529001923973328fcced37b7d0b24',
            'base_goal_sha256': 'c0c0a0fd3cf2f8760cdd2df8d4490275e9891e44b567c9087f55b9fe3c70e6f4',
            'base_sources_sha256': 'e736bc0ec2809be1d69f84188e95b7232bc24a76e7d2f82da7c1e7622f2ff551',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 하네스 진단 결함 즉시 보완 task_38e4f45e2962 '
                       'ctx_e5879c979a3e. 202366번 수령 확인이 계속 미답 환불 후보로 보이는 오류 '
                       '수정. 원문과 작성자, 지급 완료 내역이 일치할 때만 정산 사실을 표시하고 추천에서 제외. 매입 '
                       '안전선·서명·결제·환불·예약 불변.',
            'prev': 'v1.378',
            'reason': '202366번 수령 확인이 계속 미답 환불 후보로 보이는 오류 수정. 원문과 작성자, 지급 완료 '
                      '내역이 일치할 때만 정산 사실을 표시하고 추천에서 제외.',
            'sha256': 'add2938ecc458ba8127a4d0f0b3ec05bc6385303457f7f00b8ca9baccee6ed9f',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.380': {'base_agent_sha256': '35e766b7601fd0b45c5d30d5d088e391972529001923973328fcced37b7d0b24',
            'base_goal_sha256': 'c0c0a0fd3cf2f8760cdd2df8d4490275e9891e44b567c9087f55b9fe3c70e6f4',
            'base_sources_sha256': 'ce4c492d4e8ec568a469caa7c18471c61043ea59cbf8bb20e745c328a5f069eb',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 하네스 진단 결함 즉시 보완 task_38e4f45e2962 '
                       'ctx_e5879c979a3e. 202366번 조회 때 수령 확인이 미답으로 남고 구매 정산이 '
                       '누락돼 답글이 거절되는 오류 수정. look에서 검증한 지급 사실과 기존 답글 검증을 통과한 '
                       '예시를 보여 줌. 매입 안전선·서명·결제·환불·예약 불변.',
            'prev': 'v1.229',
            'reason': '202366번 조회 때 수령 확인이 미답으로 남고 구매 정산이 누락돼 답글이 거절되는 오류 수정. '
                      'look에서 검증한 지급 사실과 기존 답글 검증을 통과한 예시를 보여 줌.',
            'sha256': '42eef33646b85dfb91c29924f9e6c973c9ccd74b415f1b8a908fb41aa2ecdd23',
            'tools': ['forum']}})

HARNESS_RELEASES.update({'v1.381': {'base_agent_sha256': '35e766b7601fd0b45c5d30d5d088e391972529001923973328fcced37b7d0b24',
            'base_goal_sha256': 'c0c0a0fd3cf2f8760cdd2df8d4490275e9891e44b567c9087f55b9fe3c70e6f4',
            'base_sources_sha256': 'a2d1b3e7b4071c0d578d59349930a99391b32fae0acf84c6baf4cf9da5cc2255',
            'kind': 'shop_harness_overhaul',
            'message': 'owner item 101 결정 msg_f684666e4250 task_401bf2ee9b18. 오늘 미충족 실수요에서 보유 재고를 뺀 품목별 추가 상한 '
                       '표시. 21시 종료·기본 3종·금전 검증 불변.',
            'prev': 'v1.380',
            'reason': '오늘 미충족 실수요에서 보유 재고를 뺀 품목별 추가 상한 표시. 21시 종료·기본 3종·금전 검증 불변.',
            'sha256': '0926392b3045effac1caa3b378888100e8c986b46173948d81abfca239f09b98',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.382': {'base_agent_sha256': '2c78d8dbcc0211befcb5acec2ea270f82af549db5a63cbe93d2d0febfcc18d9f',
            'base_goal_sha256': '3a5d789be527d8aed571eb99a0e0bf9bbb63589994acc85c3e9f7aec66244610',
            'base_sources_sha256': '0b1546fe8941be8919746c08b383c9c37faefecdfcdb206f270b1d8b0dac2d30',
            'kind': 'shop_harness_overhaul',
            'message': 'owner item 101 결정 msg_f684666e4250 task_401bf2ee9b18. 오늘 미충족 실수요에서 보유 재고를 뺀 품목별 추가 상한을 '
                       'buy 검증에 반영하고 대안은 합산. 21시 종료·기본 3종·금전 검증 불변.',
            'prev': 'v1.381',
            'reason': '오늘 미충족 실수요에서 보유 재고를 뺀 품목별 추가 상한을 buy 검증에 반영하고 대안은 합산. 21시 종료·기본 3종·금전 검증 불변.',
            'sha256': 'ee1b9b042a4e3c5e8dd80c31155b6f47e27743dd4ee5e48bf1911325a5930df9',
            'tools': ['buy']}})

HARNESS_RELEASES.update({'v1.386': {'base_agent_sha256': '2c78d8dbcc0211befcb5acec2ea270f82af549db5a63cbe93d2d0febfcc18d9f',
            'base_goal_sha256': '3a5d789be527d8aed571eb99a0e0bf9bbb63589994acc85c3e9f7aec66244610',
            'base_sources_sha256': '74ac5498b9ffd3689e30375ed75fdf2a74a4d600c33da4e7fab415f691fd2f98',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 20:06 남은 시간 순위 개선 task_4ac76af63d4e '
                       'ctx_d234fd3ddaa3. 마감 관측·가격 검토 일정과 실재고 확인, 가격 선택은 에이전트에 '
                       '유지.',
            'prev': 'v1.382',
            'reason': '마감 시점 가격별 판매량·현금·보관비 비교 누락과 카드 가격 불일치 관측 보완',
            'sha256': '8183db1cf864b94a8b2973d2d847dc3f931854bb0536410ed66bf663655c01aa',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.387': {'base_agent_sha256': '2c78d8dbcc0211befcb5acec2ea270f82af549db5a63cbe93d2d0febfcc18d9f',
            'base_goal_sha256': '3a5d789be527d8aed571eb99a0e0bf9bbb63589994acc85c3e9f7aec66244610',
            'base_sources_sha256': '0290db5ac5d7c9a3e206e5e442eab31adfd47edf8b315eb911c139f8dbe4fdd9',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 20:58 막판 스퍼트 msg_67d90975fb67 '
                       'task_4ac76af63d4e ctx_d234fd3ddaa3. 마감 관측·가격 검토 일정과 '
                       '실재고 확인, 가격 선택은 에이전트에 유지.',
            'prev': 'v1.340',
            'reason': '마감 순수입 순서·소진 근거와 실재고 홍보안 추가, 21시부터 23시 30분까지 30분 단위 가격 '
                      '검토',
            'sha256': '50bfb36573b08bde3aab95391327618d6dd7c7e31eae3fe00fc8b5c8bb8545ac',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.388': {'base_agent_sha256': '2c78d8dbcc0211befcb5acec2ea270f82af549db5a63cbe93d2d0febfcc18d9f',
            'base_goal_sha256': '3a5d789be527d8aed571eb99a0e0bf9bbb63589994acc85c3e9f7aec66244610',
            'base_sources_sha256': 'fb9a39ffba5f74180c6c9318a8da79068bec6a0442590fe2dc2a4fb896f802ae',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 20:58 막판 스퍼트 msg_f218cdec5829 '
                       'task_4ac76af63d4e ctx_d234fd3ddaa3. 마감 관측·가격 검토 일정과 '
                       '실재고 확인, 가격 선택은 에이전트에 유지.',
            'prev': 'v1.387',
            'reason': '재가격 6종 동급 공개 최저 제시가 차이·최근 3시간 정산·무정산 품목의 현가 홍보안 관측 보완',
            'sha256': '3dc75db1106e452cfedca00b1457fe55341a239d470cbc22ca46672ce0492434',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.389': {'base_agent_sha256': '2c78d8dbcc0211befcb5acec2ea270f82af549db5a63cbe93d2d0febfcc18d9f',
            'base_goal_sha256': '3a5d789be527d8aed571eb99a0e0bf9bbb63589994acc85c3e9f7aec66244610',
            'base_sources_sha256': '879388b41699addce2b8c3187c0918c0b185964522896c0e57bd91d163d0429b',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 21:56 폐업 정리 세일 msg_1cc31678e0d2 '
                       'task_4ac76af63d4e ctx_d234fd3ddaa3. msg_c7a1816bb471 '
                       '현재가와 개별 원가×1.03+300 올림 중 낮은 값, 인상 없이 2개만 인하, 실가격 홍보.',
            'prev': 'v1.388',
            'reason': '폐업 정리 세일 전체 상품 개별 소폭 이익 목표가와 카드·포럼 문안 도구 추가',
            'sha256': 'f8e1f616362adb36d754840b24c7d4a892fe223b0c614068e06031781d599ca0',
            'tools': ['price']}})

HARNESS_RELEASES.update({'v1.390': {'base_agent_sha256': 'fc1c708c4d2e716d0789ccd5c2167a97dfe96d55e4630df9907ed662216bcc40',
            'base_goal_sha256': '5dc6d9a5b11b4cefd34a1f3450349ef70ddc9ca601c4512bcd24fe5d50c0703a',
            'base_sources_sha256': '6e55f3a0723eb16a1b729a68037a7f2582629880d68d99f1a2132649727db467',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 22:11 item 101 폐업 정리 세일 msg_ca9ed6c2b380 '
                       'task_4ac76af63d4e ctx_d234fd3ddaa3. 마감 관측·가격 검토 일정과 '
                       '실재고 확인, 가격 선택은 에이전트에 유지.',
            'prev': 'v1.389',
            'reason': '3시간 동급 공개 정산과 타점 최저 제시가에 따른 단위별 목표 표시와 세일 홍보',
            'sha256': '2cfe23e6b13ad0d91862c4ccda32c53e994896b828f19b8b694cede8781b220b',
            'tools': ['look']}})

HARNESS_RELEASES.update({'v1.391': {'base_agent_sha256': 'eba3743ac8b6f54f1d6376d446732bbfaf16e5d54567671f4f1c7f2cc63b48c9',
            'base_goal_sha256': 'db2008296f23b2ba7607ef93a64551e6e11bd0919622df854d67d529c7eb2944',
            'base_sources_sha256': '5dd9f3ac66351a56254f295ea408f6f35ad8804727063c699daa642c78c65659',
            'kind': 'shop_harness_overhaul',
            'message': 'owner 12-14 22:11 item 101 폐업 정리 세일 msg_ca9ed6c2b380 '
                       'task_4ac76af63d4e ctx_d234fd3ddaa3. 마감 관측·가격 검토 일정과 '
                       '실재고 확인, 가격 선택은 에이전트에 유지.',
            'prev': 'v1.390',
            'reason': '문의로 깨어난 뒤 카드 갱신만 하고 가격 변경 판매글을 누락하는 오류 보완',
            'sha256': '621b850f1363383de485120106a6835ff82c8291d5782944885eac45bcc4e7dd',
            'tools': ['look']}})
