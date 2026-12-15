"""AUTOBUY_SUNK_20261202 (owner chat 2026-12-02 "Yes, sunk cost"): the profit gate excludes the shop's storage backlog
(charged with the next lot); the full total still binds budget, reservation and payment. CAS adoption, originals kept.
  adopt | restore"""
import hashlib, json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
T = HERE.parent / 'OBTB_0202'
FILES = {'owner_batch.py': '167d0b8592b4f99c', 'native_transport.py': 'f133be78cc2c5ed7',
         'test_autobuy_resume.py': None, 'PARENT_NEXT_WINDOW_RUN.py': '826d8f1059872c62'}
J = HERE / 'journal.json'


def sha(p):
    p = Path(p)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def main(cmd):
    if cmd == 'adopt':
        pre = {n: sha(D / n) for n in FILES}
        bad = {n: (pre[n] or '')[:16] for n, h in FILES.items() if h is not None and not (pre[n] or '').startswith(h)}
        if bad:
            print(json.dumps({'adopt': 'REFUSED', 'unexpected': bad})); return 4
        (HERE / 'preserved').mkdir(exist_ok=True)
        rec = {}
        for n in FILES:
            if pre[n]:
                (HERE / 'preserved' / n).write_bytes((D / n).read_bytes())
            src = (T / n).read_bytes()
            live = (D / n).read_bytes() if pre[n] else b''
            src = src.replace(b'\r\n', b'\n')
            if b'\r\n' in live:
                src = src.replace(b'\n', b'\r\n')
            if sha(D / n) != pre[n]:
                print(json.dumps({'adopt': 'CONFLICT', 'file': n})); return 5
            tmp = D / (n + '.sunk.tmp'); tmp.write_bytes(src); os.replace(tmp, D / n)
            rec[n] = {'pre': pre[n], 'post': sha(D / n)}
        J.write_text(json.dumps(rec, indent=1))
        print(json.dumps({'adopt': 'done', 'files': {n: (v['pre'] or 'none')[:12] + ' -> ' + v['post'][:12] for n, v in rec.items()}}))
        return 0
    if cmd == 'restore':
        rec = json.loads(J.read_text()); res = {}
        for n, v in rec.items():
            if sha(D / n) != v['post']:
                res[n] = 'FOREIGN_LEFT_UNTOUCHED'; continue
            (D / n).write_bytes((HERE / 'preserved' / n).read_bytes()) if v['pre'] else (D / n).unlink(); res[n] = 'restored'
        print(json.dumps({'restore': res})); return 0
    raise SystemExit('unknown')


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
