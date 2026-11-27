import json,sys,time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path.cwd()))
from local_support import ROOT,run_id,offline_context
from role_runtime import SharedToolbox,RoleToolbox
from debugger_agent import DebuggerMind
from claude_model import ClaudeModel
root=ROOT/'.local'/run_id('debugger-opus-repair');root.mkdir(parents=True);(root/'logs').mkdir()
agent=json.loads((ROOT/'agent.json').read_text());(root/'agent.json').write_text(json.dumps(agent))
shared=SharedToolbox(root,offline_context())
args={'name':'shop_fixture','description':'Offline UI repair smoke fixture. Counts args.items; no market capability.',
      'permission':{},'logic':"def run(args, kit): return {'count':len(args.get('items',[]))+1}",
      'test':"def test(run, kit): assert run({'items':[]},kit)['count']==1"}
assert RoleToolbox(shared,'shop').forge(args)['test']=='passed'
assert RoleToolbox(shared,'shop').call('shop_fixture',{'items':[]})['ok']
owner=SimpleNamespace(root=root,minds={'shop':SimpleNamespace(pending={})},toolbox=shared,wake_role=lambda role:None)
model=ClaudeModel(dict(agent,llm=agent['role_models']['debugger']),root=root)
debug=DebuggerMind(owner,model);owner.minds['debugger']=debug
job={'id':'local-opus-repair-0001','text':'시장 미접속 합성 테스트입니다. shop_fixture는 args.items의 개수를 반환해야 하는데 1을 더하는 버그가 있습니다. 도구를 읽고 이 버그만 고쳐 적용해 주세요. 빈 배열, 2개 배열, items 누락을 검사하는 회귀 테스트를 포함해 주세요. 기존 permission={}을 유지하고 외부 요청/실거래는 하지 마세요. 적용 뒤 실제 시장 성공이 아니라 로컬 모의 도구 수정을 검증했다고 짧게 답해 주세요.','mode':'repair','status':'queued','at':time.time(),'steps':[],'changes':[]}
debug.jobs[job['id']]=job;debug.run_job(job)
result=RoleToolbox(shared,'shop').call('shop_fixture',{'items':['a','b']})
print(json.dumps({'status':job['status'],'actions':[s['action'] for s in job['steps']],'changes':job['changes'],
 'fixture_result':result,'reply':job['reply'],'market_connected':False,'evidence':str(root.relative_to(ROOT))},ensure_ascii=False))
