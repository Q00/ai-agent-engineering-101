"""Read-only source/config audit; never open wallet, token or runtime state files."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parents[2]
HERE = Path(__file__).resolve().parent
before = json.loads((HERE/'before-manifest.json').read_text())
paths = [REPO/name for name in before]
paths += [ROOT/name for name in ('market_runtime.py','forge_utf8_runtime.py','evaluation/test_market_runtime.py','evaluation/test_forge_utf8_runtime.py','test_readiness.py','evaluation/test_terra_runtime.py','evaluation/test_strategy_bootstrap.py','evaluation/test_kit_v51.py','evaluation/run_terra_regressions.py','verify_offline.py','SETUP.md','STRATEGY_BOOTSTRAP.md')]
after = {str(p.relative_to(REPO)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
normalized = {name.replace('\\','/'):digest for name,digest in before.items()}
old = json.loads((HERE/'agent.before.json').read_text(encoding='utf-8'))
new = json.loads((ROOT/'agent.json').read_text(encoding='utf-8'))
assert new['llm'] == {'base':'market'}
assert {k:v for k,v in old.items() if k!='llm'} == {k:v for k,v in new.items() if k!='llm'}
protected = [name for name in normalized if name.startswith('scripts/') or name.endswith(('/terra_runtime.py','/strategy_bootstrap.py','/strategy_bootstrap_v1.json'))]
assert all(after[name]==normalized[name] for name in protected)
def body(path):
    tree=ast.parse(path.read_text(encoding='utf-8'))
    if isinstance(tree.body[0],ast.Expr) and isinstance(tree.body[0].value,ast.Constant):
        tree.body.pop(0)
    return ast.dump(tree,include_attributes=False)
assert body(ROOT/'forge_utf8_runtime.py') == body(ROOT/'evaluation/none-splitlines-diagnosis/forge_utf8_candidate.py')
changes = {name:{'before':digest,'after':after.get(name)} for name,digest in normalized.items() if after.get(name)!=digest}
report = dict(status='PASS', config_change='llm only', shared_and_historical_runtime_bootstrap_unchanged=True,
              utf8_candidate_installed_executable_ast_equal=True,
              concurrent_live_tool_deltas={k:v for k,v in changes.items() if '/tools/' in k},
              changed_frozen_paths=changes,
              installed_source_sha256={k:v for k,v in after.items() if '/tools/' not in k},
              key_reads=0,model_calls=0,live_restart=False)
(HERE/'after-manifest.json').write_text(json.dumps(after,indent=2),encoding='utf-8')
(HERE/'audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2))
