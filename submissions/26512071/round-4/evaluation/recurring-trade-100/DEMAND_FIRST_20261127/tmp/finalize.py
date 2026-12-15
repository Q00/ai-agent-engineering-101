"""Writes MANIFEST.json (after final code) + RESULT.json from actual executions. No live writes."""
import hashlib, json, subprocess, sys, time
from pathlib import Path
T = Path(__file__).resolve().parents[1]
PY = sys.executable


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


srcs = ['candidate/demand_facts.py', 'candidate/recurring_trade_runtime.py', 'candidate/run_tests.py',
        'candidate/test_demand_first.py', 'apply_release.py']
old = json.loads((T / 'MANIFEST.json').read_text(encoding='utf-8'))
man = dict(old, sources={s: sha(T / s) for s in srcs}, baseline_sha256=sha(T / 'BASELINE.json'),
           activation_requires={'demand_facts_sha256': sha(T / 'candidate/demand_facts.py'),
                                'runtime_sha256': sha(T / 'candidate/recurring_trade_runtime.py'),
                                'note': 'load_activation now requires BOTH; current PARENT_ACTIVATION_C lacks '
                                        'demand_facts_sha256 so a released runtime stays inert until the parent pins it'},
           written_at=time.time(), written_after='final correction code + actual run_tests execution')
(T / 'MANIFEST.json').write_text(json.dumps(man, indent=1), encoding='utf-8')
ce = subprocess.run([PY, '-I', str(T / 'tmp/ce_check.py')], capture_output=True, text=True, cwd=T)
chk = subprocess.run([PY, '-I', str(T / 'apply_release.py')], capture_output=True, text=True, cwd=T)
tr = json.loads((T / 'candidate/TEST_RESULTS.json').read_text(encoding='utf-8'))
res = {
    'at': time.time(), 'model': 'claude-opus-5-5 (bounded correction run, 12 turn / $3 cap)',
    'prior_worker': {'session': '9eac973b-3bce-4384-9098-f2009f720f6f', 'exit': 'error_max_turns',
                     'note': 'capped author failure preserved; this correction is NOT a success of that worker'},
    'candidate_tests': {'ran': tr['ran'], 'failed': tr['failed'],
                        'live_status_prompt_len_with_demand_rules': tr.get('live_status_prompt_len_with_demand_rules')},
    'parent_counterexamples_v1_now': json.loads(ce.stdout or 'null') if ce.returncode == 0 else ce.stderr[-500:],
    'release_check_only_real_root': json.loads(chk.stdout.splitlines()[0]) if chk.stdout else chk.stderr[-500:],
    'existing35': 'NOT rerun by this correction; parent reported baseline and v1 candidate both 33/35 with the same 2 '
                  'pre-existing fixture drift failures (test_parent_sold_journal_quote, test_c2_vertical expected 2 '
                  'actual 3). load_activation now requires demand_facts_sha256: any legacy fixture activation without '
                  'it is refused by the candidate runtime (production not loosened); parent must rerun.',
    'parent_guard_suite': 'parent-reported 27 passed; not rerun here',
    'not_done': ['production authenticated same-quote bridge (intentionally absent; every demand execute held)',
                 'no live writes, market calls, reload, signing, activation or memory edits',
                 'fake-root apply was not exercised (check-only + tamper negatives only)'],
    'manifest_sha256': sha(T / 'MANIFEST.json'),
}
(T / 'RESULT.json').write_text(json.dumps(res, indent=1), encoding='utf-8')
print(json.dumps({k: res[k] for k in ('candidate_tests', 'parent_counterexamples_v1_now', 'release_check_only_real_root')}))
