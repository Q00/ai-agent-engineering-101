"""Parent PID+birth-owned actor reload. Existing tunnel and all ledgers preserved."""
import hashlib,importlib.util,json,os,pathlib,subprocess,time
import psutil
R=pathlib.Path(__file__).resolve().parents[2];E=pathlib.Path(__file__).parent;G=R/'evaluation/forum-engagement-claude/generation.json'
s=importlib.util.spec_from_file_location('c',E/'RECURRING_CONSUMER.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
g=json.loads(G.read_text());old=psutil.Process(g['pid']);assert abs(old.create_time()-g['created'])<.01
assert 'evaluation\\forum-engagement-claude\\activate.py' in ' '.join(old.cmdline())
assert abs(psutil.Process(g['tunnel_pid']).create_time()-g['tunnel_birth'])<.01
assert not (R/'recurring_review.lease').exists()
assert json.loads((E/'PARENT_FACTS_01_RELEASE.json').read_text())['parent_artifact_acceptance']
(E/'GENERATION_PRE_FACTS01.json').write_bytes(G.read_bytes())
old.terminate();old.wait(timeout=20)
# Only the verified actor, never the tunnel or unrelated processes.
with (E/'runtime-facts01.log').open('x',encoding='utf-8') as out:
    child=subprocess.Popen([str(R/'.venv/Scripts/python.exe'),'-u',str(R/'evaluation/forum-engagement-claude/activate.py')],cwd=R,env=c.child_env(),stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT)
    (E/'PARENT_FACTS_01_ACTOR_START.json').write_text(json.dumps({'pid':child.pid,'created':psutil.Process(child.pid).create_time(),'old_pid':g['pid'],'tunnel_pid':g['tunnel_pid'],'public_url':g['public_url'],'reload':True,'hash':hashlib.sha256((R/'recurring_trade_runtime.py').read_bytes()).hexdigest()},indent=2))
    raise SystemExit(child.wait())
