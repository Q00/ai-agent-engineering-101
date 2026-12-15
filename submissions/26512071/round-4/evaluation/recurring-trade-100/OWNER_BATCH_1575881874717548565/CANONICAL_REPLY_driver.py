"""Executable driver: run offline tests, write CANONICAL_REPLY_* artifacts (no git/live model/HTTP)."""
import json, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PY = str(ROOT / '.venv' / 'Scripts' / 'python.exe')
sys.path[:0] = [str(HERE), str(ROOT)]
res = {}
for name, mod in (('original_test_decision_transport', 'test_decision_transport'), ('canonical_reply', 'test_canonical_reply'),
                  ('batch_capture', 'test_batch_capture'), ('owner_batch', 'test_owner_batch')):
    p = subprocess.run([PY, '-m', 'unittest', '-v', mod], cwd=HERE, capture_output=True, text=True, encoding='utf-8', errors='replace')
    (HERE / ('CANONICAL_REPLY_TESTS_%s.txt' % name)).write_text(p.stdout + p.stderr, encoding='utf-8')
    tail = (p.stdout + p.stderr).strip().splitlines()[-3:]
    res[name] = {'returncode': p.returncode, 'tail': tail}
import decision_transport_launch as dt
sha = dt.source_manifest_sha()
tmpl = HERE / 'CANONICAL_REPLY_ROUTE_APPROVAL_TEMPLATE.json'
t = dt.route_template(); t['source_manifest_sha256'] = sha; t['note'] = 'canonical standard reply route; accepted:false; no approval implied'
t['accepted'] = False
tmpl.write_text(json.dumps(t, indent=1) + '\n', encoding='utf-8')
pk = json.loads((HERE / 'FRAME_PARSER_FIX_PARENT_PACKET.json').read_text(encoding='utf-8'))
actor = list(pk['actor_argv']); actor[4] = str(tmpl)
cli = str(HERE / 'batch_cli.py')
real = json.loads((ROOT / '.kit/owner_decision_transport/captures/od-4bd92e756a83e441488420a0eb444c54.json').read_bytes())['body']
c, tr, err = dt.canonicalize_reply(real['model_response_text'], real['request'])
closure = {'schema': 'canonical-reply-closure-v1', 'accepted': False, 'model': 'claude-opus-5-5',
  'source_manifest_sha256': sha, 'sources': dt.source_hashes(), 'tests': res,
  'all_tests_pass': all(v['returncode'] == 0 for v in res.values()),
  'real_capture': {'nonce': real['request']['nonce'], 'canonical_error': err, 'transform': tr,
                   'decision': json.loads(c) if c else None, 'raw_unchanged_sha256': dt.sha256(real['model_response_text']),
                   'note': 'real capture TTL expired; not executable; fresh prepare required'},
  'parent_commands': {'cwd': pk['cwd'], 'order': ['parent alone: review/accept route template (accepted:false now)',
      'parent alone: actor reload with actor_argv', 'fresh prepare (same path) after source edit', 'readonly decide'],
      'actor_argv': actor, 'prepare_argv': [PY, cli, '--prepare-decision'], 'decide_argv': [PY, cli, '--decide']},
  'not_done': ['git', 'actor reload', 'live model', 'HTTP', 'quote/pay/JWT/rootDB/livepublish/forge/cron'],
  'route_template': str(tmpl)}
(HERE / 'CANONICAL_REPLY_CLOSURE.json').write_text(json.dumps(closure, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({k: closure[k] for k in ('all_tests_pass', 'tests', 'source_manifest_sha256')}, indent=1, ensure_ascii=False))
print(closure['real_capture']['canonical_error'], closure['real_capture']['decision'] and closure['real_capture']['decision']['sku'])
