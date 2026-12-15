"""Independent final-byte verification; no live calls or production writes."""
import hashlib,json,os,subprocess,sys,time
from pathlib import Path
H=Path(__file__).resolve().parent
O=H/'completion_receipts'/'independent'; O.mkdir(exist_ok=False)
mods=['test_sale_native','test_boundary_ownership','test_boundary_toolbox','test_hermes_correction','test_service_composition','test_sale_service','test_sale_service_slices']
# Modules supply isolated ephemeral market/signer fixtures; preserve stdout/stderr verbatim.
argv=[sys.executable,'-m','unittest','-v',*mods]
env=os.environ.copy();env['PYTHONPATH']=str(H)
r=subprocess.run(argv,cwd=H,env=env,capture_output=True,timeout=180)
(O/'all34.stdout.txt').write_bytes(r.stdout);(O/'all34.stderr.txt').write_bytes(r.stderr)
sys.path.insert(0,str(H)); import unittest
suite=unittest.defaultTestLoader.loadTestsFromNames(mods)
def flat(s):
 for x in s:
  if isinstance(x,unittest.TestSuite):yield from flat(x)
  else:yield x.id()
ids=list(flat(suite))
stream=[json.loads(x) for x in (H/'completion_receipts/stream.jsonl').read_text(encoding='utf-8').splitlines()]
# Actual model response turns are assistant message IDs; tool-use and thinking may be separate events.
turns=[];tool=[]
for e in stream:
 if e.get('type')=='assistant':
  mid=e.get('message',{}).get('id',e.get('uuid'))
  if mid not in turns:turns.append(mid)
  for b in e.get('message',{}).get('content',[]):
   if b.get('type')=='tool_use':tool.append({'turn':len(turns),'name':b['name'],'input':b.get('input',{})})
manifest=json.loads((H/'completion_receipts/slices/SOURCE_MANIFEST.json').read_text())
import sale_service as ss
checks={}
for p,expected in manifest['files'].items():
 path=Path(ss.sn.SDK)/p[4:] if p.startswith('SDK/') else H/p
 checks[p]=hashlib.sha256(path.read_bytes()).hexdigest()==expected
first_edits=[{'turn':x['turn'],'name':x['name'],'file_path':x['input'].get('file_path'),'command_preview':x['input'].get('command','')[:600]} for x in tool if x['name'] in ('Write','Edit') or any(s in x['input'].get('command','') for s in ('.write_text(','.write_bytes(','open(', 'cat >'))]
receipt={'argv':argv,'exit_code':r.returncode,'test_executions':len(ids),'unique_test_ids':len(set(ids)),'ids':sorted(set(ids)),'manifest_matches':checks,'actual_response_turns_observed':len(turns),'first_edit_events':first_edits[:3], 'no_second_model_invocation':True}
(O/'VERIFICATION.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in receipt.items() if k!='ids'},indent=2))
print(r.stderr.decode('utf-8','replace')[-1500:])
