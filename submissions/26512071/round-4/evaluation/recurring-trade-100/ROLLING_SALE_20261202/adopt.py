"""ROLLING_SALE_20261202 live adoption (owner chat 2026-12-02 "판매 코드 수정해라"). One subcommand per step.
  status | adopt-code | restore-code | launch ACTIVATION.json
adopt-code: CAS per file against the exact reviewed preimage; originals already preserved under preserved/; staged bytes
written unchanged (they were patched with each file's own line endings). D/hold_maintenance.py = the staged candidate
bytes (same as the previous adoption pattern: installed copy == candidate)."""
import hashlib, json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
B = HERE.parent
D = B / 'OWNER_BATCH_1575881874717548565'
SALE = D / 'SALE_NATIVE_OPUS_20261201'
FILES = {   # live path: (staged source, reviewed preimage sha256)
    SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '2e5509157107900c'),
    SALE / 'sale_native.py': (HERE / 'staged/sale_native.py', 'ecc5917287d9ec2a'),
    SALE / 'candidate_hold_maintenance.py': (HERE / 'staged/candidate_hold_maintenance.py', '452376c31f6d7956'),
    D / 'hold_maintenance.py': (HERE / 'staged/candidate_hold_maintenance.py', '452376c31f6d7956'),
    B / 'CLEARANCE_KLEENEX_20261201/test_clearance_start.py': (HERE / 'staged/test_clearance_start.py', '508b0ecf70ecf97a'),
}
JOURNAL = HERE / 'journal_code.json'
if os.environ.get('ROLLING_ROUND') == '2':      # round 2: empty-offer phase keep-alive (sale_service + HOLD only)
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '33256655aa45'),
             SALE / 'candidate_hold_maintenance.py': (HERE / 'staged/candidate_hold_maintenance.py', '31b18981761c'),
             D / 'hold_maintenance.py': (HERE / 'staged/candidate_hold_maintenance.py', '31b18981761c')}
    JOURNAL = HERE / 'journal_code_r2.json'
if os.environ.get('ROLLING_ROUND') == '3':      # round 3: stock offers, several units per SKU, stock-select RPC
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '48288558f046'),
             SALE / 'sale_native.py': (HERE / 'staged/sale_native.py', 'dbea66070e37'),
             SALE / 'test_sale_native.py': (HERE / 'staged/test_sale_native.py', 'fa4e37917fc8ffd0'),
             D / 'decision_transport_launch.py': (HERE / 'staged/decision_transport_launch.py', 'a193dfbf7bebcd55')}
    JOURNAL = HERE / 'journal_code_r3.json'
if os.environ.get('ROLLING_ROUND') == '4':      # round 4: held floor = goods + gas (storage sunk) + promo-post RPC
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', 'b7dcd1ed1733'),
             D / 'decision_transport_launch.py': (HERE / 'staged/decision_transport_launch.py', '6baaa8c0ee5b')}
    JOURNAL = HERE / 'journal_code_r4.json'

if os.environ.get('ROLLING_ROUND') == '5':      # round 5 (owner chat "Yes, reprice"): Market AI re-price of held units
    W_ = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', 'c4e3d134d9a8'),
             HERE / 'rolling.py': (HERE / 'staged/rolling.py', 'edadaf9f5e86'),
             HERE / 'rolling_select.py': (HERE / 'staged/rolling_select.py', 'aef577c58dcd'),
             W_ / 'renew.py': (W_ / 'renew_r5.py', '19d8168c3202')}
    JOURNAL = HERE / 'journal_code_r5.json'

if os.environ.get('ROLLING_ROUND') == '6':      # round 6: fee-table keys as str (facts digest survives JSON round trip)
    FILES = {HERE / 'rolling_select.py': (HERE / 'staged/rolling_select.py', '4074ed58e110')}
    JOURNAL = HERE / 'journal_code_r6.json'

if os.environ.get('ROLLING_ROUND') == '7':      # round 7 (owner chat "비식품만 사"): auto-buy searches kind 'goods' only
    FILES = {D / 'decision_transport_launch.py': (HERE / 'staged/decision_transport_launch.py', 'f8c6b96856a6b411')}
    JOURNAL = HERE / 'journal_code_r7.json'

if os.environ.get('ROLLING_ROUND') == '8':      # round 8 (owner chat "왜 안팔려 원인 분석및 홍보 진행"): card pitch text
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', 'd3fb56a59a6224c8')}
    JOURNAL = HERE / 'journal_code_r8.json'

if os.environ.get('ROLLING_ROUND') == '9':      # round 9 (owner chat "경쟁가 보여줘"): competitor prices in selection facts
    FILES = {HERE / 'rolling_select.py': (HERE / 'staged/rolling_select.py', '1731a60ad94494cb')}
    JOURNAL = HERE / 'journal_code_r9.json'

if os.environ.get('ROLLING_ROUND') == '10':     # round 10 (owner chat "등급별로 바꿔"): selection = the unit sold next
    W_ = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
    FILES = {HERE / 'rolling_select.py': (HERE / 'staged/rolling_select.py', '8f6633b741943418'),
             W_ / 'renew.py': (W_ / 'renew_r10.py', '522be6d3ec77ce9f')}
    JOURNAL = HERE / 'journal_code_r10.json'

if os.environ.get('ROLLING_ROUND') == '11':     # round 11 (owner chat "실제 가스비로"): floor uses the actual receipt fee
    W_ = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '6ad6e965bcc8768e'),
             HERE / 'rolling.py': (HERE / 'staged/rolling.py', '6f953fc245a251b1'),
             HERE / 'rolling_select.py': (HERE / 'staged/rolling_select.py', 'b147a2d5aa687a78'),
             W_ / 'renew.py': (W_ / 'renew_r11.py', '7686442f722eb2cb')}
    JOURNAL = HERE / 'journal_code_r11.json'

if os.environ.get('ROLLING_ROUND') == '12':     # round 12 (owner chat "+100 (총 200)"): lifetime cap 100 -> 200 tOKRW
    FILES = {D / 'owner_batch.py': (HERE / 'staged/owner_batch.py', '970c414eb7eb8987'),
             D / 'continuous_owner_buy.py': (HERE / 'staged/continuous_owner_buy.py', '2a48693a15d29ff9')}
    JOURNAL = HERE / 'journal_code_r12.json'

if os.environ.get('ROLLING_ROUND') == '13':     # round 13 (owner chat "예, 고쳐줘"): bulk lots, up to 5 units per payment
    FILES = {D / 'native_transport.py': (HERE / 'staged/native_transport.py', '2d2cad7d2c01a9ec'),
             D / 'owner_batch.py': (HERE / 'staged/owner_batch.py', '3d49ac86c444c4b6'),
             D / 'decision_transport_launch.py': (HERE / 'staged/decision_transport_launch.py', '08bfcf84a125d1db'),
             SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', 'b40c5f842fe58281'),
             HERE / 'rolling.py': (HERE / 'staged/rolling.py', '0af2b7c80ed83d2c'),
             HERE / 'rolling_select.py': (HERE / 'staged/rolling_select.py', '4078cc7a62aec4d9')}
    JOURNAL = HERE / 'journal_code_r13.json'

if os.environ.get('ROLLING_ROUND') == '14':     # round 14 (owner chat "홍보 열심히 / 피드백"): threaded replies, ask post
    FILES = {HERE / 'promo.py': (HERE / 'staged/promo.py', 'fc99df20c22c92de')}
    JOURNAL = HERE / 'journal_code_r14.json'

if os.environ.get('ROLLING_ROUND') == '15':     # round 15 (customer feedback 77472): converse facts carry real expiry
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '3183ef0cc9865978')}
    JOURNAL = HERE / 'journal_code_r15.json'

if os.environ.get('ROLLING_ROUND') == '18':     # round 18 (owner chat "원가와 같이 팔고 모객" -> "적용해"): 24 h traffic band
    FILES = {HERE / 'rolling_select.py': (HERE / 'staged/rolling_select.py', '42364afc2e9138cf'),
             HERE / 'promo.py': (HERE / 'staged/promo.py', '7cbaf5c0e66010f9')}
    JOURNAL = HERE / 'journal_code_r18.json'

if os.environ.get('ROLLING_ROUND') == '19':     # round 19 (owner chat: implement now, adopt when few customers): converse fail reason + re-ask
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '712591dc3a0dc5e1')}
    JOURNAL = HERE / 'journal_code_r19.json'

if os.environ.get('ROLLING_ROUND') == '20':     # round 20 (owner chat "유통기한 30일 이상 식품도 사게 해줘"): goods + food shelf >= 720 h
    FILES = {D / 'decision_transport_launch.py': (HERE / 'staged/decision_transport_launch.py', 'fe33c18e57f5f0e0')}
    JOURNAL = HERE / 'journal_code_r20.json'

if os.environ.get('ROLLING_ROUND') == '21':     # round 21 (owner chat "홍보 글 형식도 상위 가게처럼 바꿔줘"): numbered stock post
    FILES = {HERE / 'promo.py': (HERE / 'staged/promo.py', '578e280f11788098')}
    JOURNAL = HERE / 'journal_code_r21.json'

if os.environ.get('ROLLING_ROUND') == '22':     # round 22 (owner chat "2안 상품값까지 할인"): clearance floor = goods for 3 SKUs
    FILES = {HERE / 'rolling_select.py': (HERE / 'staged/rolling_select.py', '947083a2811af9fc'),
             HERE / 'rolling.py': (HERE / 'staged/rolling.py', '87f38e3b4288051b'),
             SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', 'f94dc4801fd984d0')}   # r22b: held floor check
    JOURNAL = HERE / 'journal_code_r22.json'

if os.environ.get('ROLLING_ROUND') == '23':     # round 23 (owner chat "다 하자"): 'ask' post + catalog notice (세제 등 없음)
    FILES = {HERE / 'promo.py': (HERE / 'staged/promo.py', 'da0add31214fdd5b')}
    JOURNAL = HERE / 'journal_code_r23.json'

if os.environ.get('ROLLING_ROUND') == '24':     # round 24 (owner chat "Yes, 6-hour warranty"): goods 6 h, with forge_r24 v12
    FILES = {SALE / 'sale_native.py': (HERE / 'staged/sale_native.py', 'c9224ee141f6a381'),
             SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '55e212f3a9c49451')}
    JOURNAL = HERE / 'journal_code_r24.json'

if os.environ.get('ROLLING_ROUND') == '25':     # round 25 (owner chat "3% for past buyers"): with forge_r25 v13
    FILES = {SALE / 'sale_native.py': (HERE / 'staged/sale_native.py', 'af4c1fd0316e6241'),
             SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '5f8461927099ff9b')}
    JOURNAL = HERE / 'journal_code_r25.json'

if os.environ.get('ROLLING_ROUND') == '26':     # round 26 (owner chat "예산 300으로 올려줘"): lifetime cap 200 -> 300 tOKRW
    FILES = {D / 'owner_batch.py': (HERE / 'staged/owner_batch.py', '1e8bf66b381a988e'),
             D / 'continuous_owner_buy.py': (HERE / 'staged/continuous_owner_buy.py', '21d571c507364f65')}
    JOURNAL = HERE / 'journal_code_r26.json'

if os.environ.get('ROLLING_ROUND') == '27':     # round 27 (customer feedback): warranty text matches the signed checkout
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '8e28a94811bca99a')}
    JOURNAL = HERE / 'journal_code_r27.json'

if os.environ.get('ROLLING_ROUND') == '32':     # round 32 (owner chat "500까지 하자"): lifetime cap 300 -> 500 tOKRW
    FILES = {D / 'owner_batch.py': (HERE / 'staged/owner_batch.py', 'dee272ca6b14a6dd'),
             D / 'continuous_owner_buy.py': (HERE / 'staged/continuous_owner_buy.py', '6f9bc0ed81568efb')}
    JOURNAL = HERE / 'journal_code_r32.json'

if os.environ.get('ROLLING_ROUND') == '33':     # round 33 (owner chat "예산 1000까지 올려"): lifetime cap 500 -> 1000 tOKRW
    FILES = {D / 'owner_batch.py': (HERE / 'staged/owner_batch.py', '3facc3af9df11fbe'),
             D / 'continuous_owner_buy.py': (HERE / 'staged/continuous_owner_buy.py', '390a1d0e06204429')}
    JOURNAL = HERE / 'journal_code_r33.json'

if os.environ.get('ROLLING_ROUND') == '35':     # round 35 (owner chat "판매 잘 되게 세팅"): one model retry on non-reply moves
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '42599b34c02c6f96')}
    JOURNAL = HERE / 'journal_code_r35.json'

if os.environ.get('ROLLING_ROUND') == '36':     # round 36 (customer feedback: claimed item said unlisted): pending-checkout facts
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', 'a87d9791a41ed524')}
    JOURNAL = HERE / 'journal_code_r36.json'

if os.environ.get('ROLLING_ROUND') == '37':     # round 37 (owner chat "30초로 낮춰"): buyer MIN_OPEN_S 90 -> 30
    FILES = {D / 'continuous_owner_buy.py': (HERE / 'staged/continuous_owner_buy.py', 'f12864f80dcb2dfe'),
             D / 'PARENT_NEXT_WINDOW_RUN.py': (HERE / 'staged/PARENT_NEXT_WINDOW_RUN.py', '0763c528e0e026df')}
    JOURNAL = HERE / 'journal_code_r37.json'

if os.environ.get('ROLLING_ROUND') == '38':     # round 38 (owner chat: listed SKUs first): slots full -> buy listed SKUs only
    FILES = {D / 'PARENT_NEXT_WINDOW_RUN.py': (HERE / 'staged/PARENT_NEXT_WINDOW_RUN.py', '31ca3d93b1e45205')}
    JOURNAL = HERE / 'journal_code_r38.json'

if os.environ.get('ROLLING_ROUND') == '39':     # round 39 (repair of r37): claimed window ended during decision -> clean no-quote, not latch
    FILES = {D / 'continuous_owner_buy.py': (HERE / 'staged/continuous_owner_buy.py', 'b4367f5feda7e535')}
    JOURNAL = HERE / 'journal_code_r39.json'

if os.environ.get('ROLLING_ROUND') == '40':     # round 40 (owner chat: block both): stock cap 2 + last-cost >= listed price
    FILES = {D / 'PARENT_NEXT_WINDOW_RUN.py': (HERE / 'staged/PARENT_NEXT_WINDOW_RUN.py', '8a35b1f83d0f12c8')}
    JOURNAL = HERE / 'journal_code_r40.json'

if os.environ.get('ROLLING_ROUND') == '41':     # round 41 (owner chat: buy more actively): drop r38 listed-only catalog narrowing
    FILES = {D / 'PARENT_NEXT_WINDOW_RUN.py': (HERE / 'staged/PARENT_NEXT_WINDOW_RUN.py', '91706ab4a51bc915')}
    JOURNAL = HERE / 'journal_code_r41.json'

if os.environ.get('ROLLING_ROUND') == '42':     # round 42 (owner chat: fix food no-warranty): food 6 h too, with forge_r42 v14
    FILES = {SALE / 'sale_native.py': (HERE / 'staged/sale_native.py', '29611098825e2a10'),
             SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '8cf45b9b877afce8')}
    JOURNAL = HERE / 'journal_code_r42.json'

if os.environ.get('ROLLING_ROUND') == '43':     # round 43 (owner chat: floor = purchase price): held floor = paid unit price + gas
    FILES = {HERE / 'rolling.py': (HERE / 'staged/rolling.py', '4b779deb600fe3e4'),
             HERE / 'rolling_select.py': (HERE / 'staged/rolling_select.py', 'e7863c3401a764b8')}
    JOURNAL = HERE / 'journal_code_r43.json'

if os.environ.get('ROLLING_ROUND') == '44':     # round 44 (fix r43): held cost check cost <= goods <= acquisition
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '88a920d8f6ca4539')}
    JOURNAL = HERE / 'journal_code_r44.json'

if os.environ.get('ROLLING_ROUND') == '45':     # round 45 (owner chat "고쳐"): chat retries fast model-desk OSError
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '77500730876cbb67')}
    JOURNAL = HERE / 'journal_code_r45.json'

if os.environ.get('ROLLING_ROUND') == '46':     # round 46 (owner chat "한도 올려" -> 2,000): lifetime cap 1000 -> 2000 tOKRW
    FILES = {D / 'owner_batch.py': (HERE / 'staged/owner_batch.py', '2de7c501795afa2b'),
             D / 'continuous_owner_buy.py': (HERE / 'staged/continuous_owner_buy.py', 'da24b7d25379ee13')}
    JOURNAL = HERE / 'journal_code_r46.json'

if os.environ.get('ROLLING_ROUND') == '47':     # round 47 (owner chat "생필품 매입(B)"): public-ledger sell-through demand post
    FILES = {D / 'owner_batch.py': (HERE / 'staged/owner_batch.py', '99539c43899cab2b'),
             D / 'decision_transport_launch.py': (HERE / 'staged/decision_transport_launch.py', 'f6a45a736a65a82c'),
             D / 'PARENT_NEXT_WINDOW_RUN.py': (HERE / 'staged/PARENT_NEXT_WINDOW_RUN.py', '2f3bdf79271cd602')}
    JOURNAL = HERE / 'journal_code_r47.json'

if os.environ.get('ROLLING_ROUND') == '49':     # round 49 (owner chat "시장가로 낮춰"): re-price max = 24 h market median
    FILES = {HERE / 'rolling_select.py': (HERE / 'staged/rolling_select.py', 'a73240a59a97913f')}
    JOURNAL = HERE / 'journal_code_r49.json'

if os.environ.get('ROLLING_ROUND') == '50':     # round 50 (owner chat "checkout_failed 원인 찾아서 고쳐"): loyalty permit
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', 'f03e7e73ccf34d96')}
    JOURNAL = HERE / 'journal_code_r50.json'

if os.environ.get('ROLLING_ROUND') == '53':     # round 53 (owner chat "원인 기록 추가"): log the model desk's own 503 reason (sanitized)
    FILES = {HERE.parents[2] / 'market_runtime.py': (HERE / 'staged/market_runtime.py', '8a21dc7a7dc20482')}
    JOURNAL = HERE / 'journal_code_r53.json'
if os.environ.get('ROLLING_ROUND') == '52':     # round 52 (owner chat "결제 실패 문제도 고쳐"): permit_open swap grace for in-flight checkouts
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', 'e700952ea6e7adb1')}
    JOURNAL = HERE / 'journal_code_r52.json'
if os.environ.get('ROLLING_ROUND') == '51':     # round 51 (owner chat "찾아서 고쳐"): issued-checkout facts from SIGN_JOURNAL
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '844c9f1ef6af8499')}
    JOURNAL = HERE / 'journal_code_r51.json'

if os.environ.get('ROLLING_ROUND') == '30':     # round 30 (owner chat "이대로 올려"): one fixed forum notice kind
    FILES = {HERE / 'promo.py': (HERE / 'staged/promo.py', 'e1670d9f8b2d65b5')}
    JOURNAL = HERE / 'journal_code_r30.json'


def sha(p):
    p = Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def out(x):
    print(json.dumps(x, indent=1, default=str))


def main(argv):
    cmd = argv[0]
    if cmd == 'status':
        out({(str(p.relative_to(B)) if B in p.parents else str(p)): (sha(p) or '')[:16] for p in FILES}); return 0
    if cmd == 'adopt-code':
        bad = {str(p.name): (sha(p) or '')[:16] for p, (_, pre) in FILES.items() if not (sha(p) or '').startswith(pre)}
        if bad:
            out({'adopt': 'REFUSED', 'unexpected_preimage': bad}); return 4
        rec = {}
        for p, (src, pre) in FILES.items():
            if not (sha(p) or '').startswith(pre):
                JOURNAL.write_text(json.dumps(rec, indent=1)); out({'adopt': 'CONFLICT', 'file': str(p)}); return 5
            before = sha(p)
            tmp = Path(str(p) + '.rolling.tmp'); tmp.write_bytes(src.read_bytes()); os.replace(tmp, p)
            rec[str(p)] = {'pre': before, 'post': sha(p)}
        JOURNAL.write_text(json.dumps(rec, indent=1))
        out({'adopt': 'done', 'files': {Path(k).name: v['pre'][:12] + ' -> ' + v['post'][:12] for k, v in rec.items()}}); return 0
    if cmd == 'restore-code':
        rec = json.loads(JOURNAL.read_text()); res = {}
        names = {'sale_service.py': 'sale_service.py', 'sale_native.py': 'sale_native.py',
                 'candidate_hold_maintenance.py': 'candidate_hold_maintenance.py', 'hold_maintenance.py': 'D_hold_maintenance.py',
                 'test_clearance_start.py': 'test_clearance_start.py', 'test_sale_native.py': 'test_sale_native.py', 'decision_transport_launch.py': 'decision_transport_launch.py',
                 'rolling.py': 'rolling.py', 'rolling_select.py': 'rolling_select.py', 'renew.py': 'renew.py',
                 'owner_batch.py': 'owner_batch.py', 'continuous_owner_buy.py': 'continuous_owner_buy.py',
                 'native_transport.py': 'native_transport.py', 'promo.py': 'promo.py',
                 'PARENT_NEXT_WINDOW_RUN.py': 'PARENT_NEXT_WINDOW_RUN.py'}
        for k, v in rec.items():
            p = Path(k)
            if sha(p) != v['post']:
                res[k] = 'FOREIGN_LEFT_UNTOUCHED'; continue
            p.write_bytes((HERE / {'2': 'preserved_r1', '3': 'preserved_r2', '4': 'preserved_r3', '5': 'preserved_r4', '6': 'preserved_r5', '7': 'preserved_r6', '8': 'preserved_r7', '9': 'preserved_r8', '10': 'preserved_r9', '11': 'preserved_r10', '12': 'preserved_r11', '13': 'preserved_r12', '14': 'preserved_r13', '15': 'preserved_r14', '18': 'preserved_r17', '19': 'preserved_r18', '20': 'preserved_r19', '21': 'preserved_r20', '22': 'preserved_r21', '23': 'preserved_r22', '24': 'preserved_r23', '25': 'preserved_r24', '26': 'preserved_r25', '27': 'preserved_r26', '30': 'preserved_r29', '32': 'preserved_r31', '33': 'preserved_r32', '35': 'preserved_r34', '36': 'preserved_r35', '37': 'preserved_r36', '38': 'preserved_r37', '39': 'preserved_r38', '40': 'preserved_r39', '41': 'preserved_r40', '42': 'preserved_r41', '43': 'preserved_r42', '44': 'preserved_r43', '45': 'preserved_r44', '46': 'preserved_r45', '47': 'preserved_r46', '49': 'preserved_r48', '50': 'preserved_r49', '51': 'preserved_r50', '52': 'preserved_r51', '53': 'preserved_r52'}.get(os.environ.get('ROLLING_ROUND'), 'preserved') / names[p.name]).read_bytes()); res[k] = 'restored' if sha(p) == v['pre'] else 'MISMATCH'
        out({'restore': res}); return 0
    if cmd == 'launch':
        appr = os.environ.get('CLR_APPR')
        if not appr:
            out({'launch': 'REFUSED', 'why': 'CLR_APPR'}); return 4
        sys.path.insert(0, 'C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_clearance_v1')
        import clearance_window as cw
        cw.put(activation=str(Path(argv[1]).resolve()), rolling=True)
        return cw.main(['launch-sale'])
    raise SystemExit('unknown')


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
