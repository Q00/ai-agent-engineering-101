"""ROLLING_SALE r47 (owner chat 2026-12-09 "생필품 매입(B)"). Run AFTER `ROLLING_ROUND=47 adopt.py adopt-code`.
  install-module | seed-state <seed.json> | write-approval
install-module : copies staged/market_sellthrough.py to D (new file; refuses if a different file is already there).
seed-state     : writes D/CONTINUOUS_BUY_STATE/market_sellthrough_state.json from a public-ledger seed (only if absent).
write-approval : continuous-buy approval re-pinned to the adopted sources (same template as r46; cap 2000 unchanged).
Never prints keys/tokens/JWT."""
import hashlib, json, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
APPROVAL = D / 'CONTINUOUS_BUY_APPROVAL.json'
MODULE = D / 'market_sellthrough.py'
STATE = D / 'CONTINUOUS_BUY_STATE' / 'market_sellthrough_state.json'
OWNER = ('owner chat 2026-12-09 "상위권 사람들 분석" -> "방안 만들어" -> "그래 시작해" -> "생필품 매입(B)" '
         '(cap: 2026-12-08 "한도 올려" -> "2,000 tOKRW")')


def sha(p):
    p = Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def out(x):
    print(json.dumps(x, ensure_ascii=False, indent=1, default=str))


def install_module():
    src = HERE / 'staged' / 'market_sellthrough.py'
    if MODULE.exists() and sha(MODULE) != sha(src):
        out({'install': 'REFUSED', 'why': 'different_file_present', 'sha': sha(MODULE)[:16]}); return 4
    shutil.copyfile(src, MODULE)
    out({'install': 'done', 'sha': sha(MODULE)[:16]}); return 0


def seed_state(seed):
    if STATE.exists():
        out({'seed': 'skipped_present'}); return 0
    s = json.loads(Path(seed).read_text(encoding='utf-8'))
    assert type(s.get('cursor')) is int and isinstance(s.get('settles'), list) and isinstance(s.get('supplies'), list)
    STATE.write_text(json.dumps(s), encoding='utf-8')
    out({'seed': 'written', 'cursor': s['cursor']}); return 0


def write_approval():
    sys.path[:0] = [str(D)]
    import continuous_owner_buy as C
    R = C.load_runner()
    keep = HERE / 'CONTINUOUS_BUY_APPROVAL.before_sellthrough.json'
    if APPROVAL.exists() and not keep.exists():
        keep.write_bytes(APPROVAL.read_bytes())
    a = C.template(R)
    a.update(accepted=True, approved_by=OWNER,
             change='r47: public-ledger market sell-through summary added as one honestly labelled demand post '
                    '(demand_kind market_sellthrough); Market AI still chooses SKU/qty/resale; owner buy policy, r34/r40 '
                    'filters, cost floor and the 2000 tOKRW lifetime cap unchanged')
    APPROVAL.write_text(json.dumps(a, indent=2, ensure_ascii=False), encoding='utf-8')
    out({'approval': 'written', 'problems': C.approval_problems(R)}); return 0


if __name__ == '__main__':
    cmd = sys.argv[1]
    sys.exit(install_module() if cmd == 'install-module' else seed_state(sys.argv[2]) if cmd == 'seed-state'
             else write_approval() if cmd == 'write-approval' else 2)
