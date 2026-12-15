"""READ-ONLY verification (parent, any time): live gate counters/events, SDK forge.jsonl attempts for the allowed name,
installed official wrapper hashes + static pin/anchor checks, request receipts. Writes nothing; prints JSON.
Exit 0 = consistent (<=1 admitted original, receipts coherent), 1 = inconsistency, needs parent attention."""
import hashlib
import json
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parent
ROOT = TASK.parents[2]
sys.path.insert(0, str(TASK))
import forge_gate  # noqa: E402

HELPER_SHA = '54f3c228bdb92f76314dd4df91f02bf5fa5b2b786f3e4c70af1cb2b0d1beb97a'
ARCHIVE_SHA = 'bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'
A = " if a.get('mandate_id')!=M or a.get('max_tokrw')!=100 or a.get('go') is not True:return fail('authorization')\\n"
B = " w=_gate(sku,N,prior,er,u,total,qid,deadline)\\n if w:return fail(w)\\n"


def jl(p):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def sha(p):
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


def main():
    s = forge_gate.LIVE.state
    st = forge_gate.Gate(forge_gate.LIVE).status()
    adm, done = jl(s / 'admission.json'), jl(s / 'completion.json')
    denied = [jl(p) for p in sorted((s / 'denied').glob('*.json'))] if (s / 'denied').is_dir() else []
    t0 = (jl(TASK / 'logs/gate_marker.json') or {}).get('at', 0)
    sdk = []
    fl = ROOT / 'logs/forge.jsonl'
    if fl.exists():
        for line in fl.read_text(encoding='utf-8').splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get('ts', 0) >= int(t0) and t0:
                sdk.append({k: e.get(k) for k in ('ts', 'tool', 'version', 'passed', 'error')})
    d = ROOT / 'tools' / forge_gate.ALLOWED
    logic = (d / 'logic.py').read_text(encoding='utf-8') if (d / 'logic.py').exists() else None
    rec = {'gate': st, 'admission': adm, 'completion': done, 'denied_count': len(denied),
           'denied_reasons': sorted({(x or {}).get('reason') for x in denied}),
           'sdk_forge_attempts_since_gate': sdk,
           'installed': {f: sha(d / f) for f in ('permission.yml', 'logic.py', 'test.py', 'forge.json')},
           'static': None if logic is None else {
               'helper_pin_present': HELPER_SHA in logic, 'archive_pin_present': ARCHIVE_SHA in logic,
               'anchor_A_literal_once': logic.count(A) == 1, 'insert_B_literal_once': logic.count(B) == 1,
               'real_crlf_normalization': ".replace('\\r\\n','\\n')" in logic, 'testing_early_return': 'kit.testing' in logic},
           'request': {'file_sha256': sha(TASK / 'FORGE_REQUEST.txt'), 'sent': jl(TASK / 'logs/FORGE_REQUEST_SENT.json'),
                       'response_present': (TASK / 'logs/FORGE_REQUEST_RESPONSE.json').exists(),
                       'unknown_present': (TASK / 'logs/FORGE_REQUEST_OUTCOME_UNKNOWN.json').exists()}}
    issues = []
    if len(sdk) > 1 or any(e['tool'] != forge_gate.ALLOWED for e in sdk):
        issues.append('more_than_one_or_other_sdk_forge_since_gate')
    if sdk and not adm:
        issues.append('sdk_forge_without_admission')
    if rec['request']['sent'] and rec['request']['sent'].get('request_sha256') != rec['request']['file_sha256']:
        issues.append('request_file_changed_after_send')
    if done and isinstance(done.get('result'), dict) and done['result'].get('test') == 'passed':
        if done.get('installed_sha256', {}).get('logic.py') != rec['installed']['logic.py']:
            issues.append('installed_logic_differs_from_admitted_completion')
    rec['issues'] = issues
    print(json.dumps(rec, indent=1, ensure_ascii=False, default=str))
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())
