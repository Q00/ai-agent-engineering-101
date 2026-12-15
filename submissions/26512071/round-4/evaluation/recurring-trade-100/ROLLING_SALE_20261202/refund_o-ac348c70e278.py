"""Owner-approved warranty refund (owner chat 2026-12-14 "환불해").
Order o-ac348c70e278: 로지텍 K650 무선 키보드 (G91c3568f, unit u-aa1935050fba), 43,477 credits, buyer 강예준-9122,
settled 12-14 10:17, market 'broken' 15:04 = 4.77 h after sale, inside our 6 h goods warranty.
Sends exactly 43,477 credits (43.477 tOKRW) from the shop wallet to the buyer's joined address, once.
A marker file refuses a second run. Prints only the tx hash and amounts (no key material)."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, 'C:/Users/qkrgk/Projects/agent-course-round4/scripts/round4')
import maroo

ORDER, CREDITS = 'o-ac348c70e278', 43477
BUYER = '0xadc50345c7ce142D84f2ac963fB3b1f949D1DaF4'          # ledger join seq 32, name 강예준-9122
HERE = Path(__file__).resolve().parent
MARK = HERE / ('REFUND_%s.json' % ORDER)
KEY = Path('C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/shop_wallet.key')

if MARK.exists():
    print(json.dumps({'refund': 'ALREADY_SENT', 'record': json.loads(MARK.read_text(encoding='utf-8'))})); sys.exit(3)
w = maroo.Wallet.load(KEY)
assert w.address.lower() == '0x8677be9b47622ab64b74c25f56bac5777f2a0ce2', 'unexpected shop wallet'
wei = CREDITS * maroo.CREDIT_WEI
before = maroo.balance(w.address)
assert before > wei + maroo.GAS_RESERVE, 'insufficient shop balance'
MARK.write_text(json.dumps({'order': ORDER, 'to': BUYER, 'credits': CREDITS, 'state': 'SENDING', 'at': time.time()}),
                encoding='utf-8')
tx = maroo.pay(w, BUYER, wei, ('refund %s warranty' % ORDER).encode())
rec = {'order': ORDER, 'to': BUYER, 'credits': CREDITS, 'tokrw': wei / 1e18, 'tx': tx, 'state': 'SENT', 'at': time.time(),
       'shop_balance_before': before / 1e18, 'shop_balance_after': maroo.balance(w.address) / 1e18}
MARK.write_text(json.dumps(rec), encoding='utf-8')
print(json.dumps(rec))
