"""FRAME_PARSER_FIX driver: patch source, copy exact stage1 fixtures, append tests, run, write receipt.
Captures are read-only (hashed before/after); only body.trail.stage1_text is extracted."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CAPS = [ROOT / '.kit/owner_decision_transport/captures' / (n + '.json') for n in
        ('od-ea814efdadeabb71ef22d4069cf38d6e', 'od-37e747ea12353ce8ab5c22074eeeb381')]
SRC, TEST = HERE / 'decision_transport_launch.py', HERE / 'test_decision_transport.py'


def h(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


before = {c.name: h(c) for c in CAPS}
pre = {SRC.name: h(SRC), TEST.name: h(TEST)}
if 'def parse_frame' not in SRC.read_text(encoding='utf-8'):
    subprocess.run([sys.executable, '-I', str(HERE / 'FRAME_PARSER_FIX_patch_tool.py'), str(SRC)], check=True)
fx = HERE / 'FRAME_PARSER_FIX_fixtures.json'
if not fx.exists():
    items = []
    for c in CAPS:
        t = json.loads(c.read_bytes())['body']['trail']['stage1_text']
        items.append({'capture': c.name, 'capture_sha256': before[c.name], 'nonce': c.stem, 'stage1_text': t,
                      'stage1_sha256': hashlib.sha256(t.encode('utf-8')).hexdigest()})
    fx.write_text(json.dumps({'schema': 'frame-parser-fix-fixtures-v1', 'fixtures': items}, ensure_ascii=False,
                             indent=1), encoding='utf-8')
snip = (HERE / 'FRAME_PARSER_FIX_tests_snippet.py').read_text(encoding='utf-8')
bad = snip[snip.index("        self.assertIn(fr['payload'], json.loads("):snip.index("        q, err = dt.parse_queries(t, n)\n        self.assertIsNone(err)\n        self.assertEqual(len(q), 12)\n\n    def test_full")]
snip = snip.replace(bad, "        self.assertEqual(fr['payload'], json.loads(t[t.index('\"data\":') + 7:t.rindex('\"}', 0, t.rindex('\"}'))"
                         " + 1]))\n")
tt = TEST.read_text(encoding='utf-8')
if 'FRAME_PARSER_FIX' not in tt:
    main = "\n\nif __name__ == '__main__':"
    if main in tt:
        i = tt.index(main)
        tt = tt[:i] + snip.rstrip('\n') + '\n' + tt[i:]
    else:
        tt = tt.rstrip('\n') + '\n' + snip
    TEST.write_text(tt, encoding='utf-8')
cmd = [sys.executable, '-m', 'unittest', '-v', 'test_decision_transport']
r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, encoding='utf-8', errors='replace')
tail = r.stderr.strip().splitlines()[-3:]
after = {c.name: h(c) for c in CAPS}
print(r.stderr[-6000:])
receipt = {'schema': 'frame-parser-fix-receipt-v1', 'author_model': 'claude-opus-5-5',
           'test_command': ' '.join(['python', '-m', 'unittest', '-v', 'test_decision_transport']) + '  (cwd=' + HERE.name + ')',
           'python': sys.executable, 'returncode': r.returncode, 'result_tail': tail,
           'tests_ran': next((l for l in tail if l.startswith('Ran ')), None),
           'source_sha256_before': pre, 'source_sha256_after': {SRC.name: h(SRC), TEST.name: h(TEST)},
           'fixtures_sha256': h(fx), 'captures_sha256_before': before, 'captures_sha256_after': after,
           'captures_unchanged': before == after, 'gate': 'parent_pending', 'deployment': 'none',
           'live_http_model_db_actions': 'none', 'approved_or_run': False,
           'scope': [SRC.name, TEST.name, 'FRAME_PARSER_FIX_*']}
(HERE / 'FRAME_PARSER_FIX_RECEIPT.json').write_text(json.dumps(receipt, indent=1), encoding='utf-8')
print(json.dumps({k: receipt[k] for k in ('returncode', 'tests_ran', 'captures_unchanged')}))
