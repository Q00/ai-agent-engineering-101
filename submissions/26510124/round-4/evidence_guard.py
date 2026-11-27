"""Behavioral admission for model-written observations, independent of their tests."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from purchase_repair import save

OUTPUTS={'state/shop/evidence.json','state/shop/evidence_raw.json','state/shop/observed.json',
         'state/shop/evidence.tmp','state/shop/evidence_raw.tmp','state/shop/observed.tmp',
         'state/shop/evidence.json.tmp','state/shop/evidence_raw.json.tmp','state/shop/observed.json.tmp'}


class EvidenceGuard:
    def __init__(self,root):self.root=Path(root)

    def verify(self,args, *, latency=False):
        permission=args.get('permission',{})
        try:
            if (permission.get('wallet') or permission.get('exec') or permission.get('handles')
                    or permission.get('identity')!=['shop']
                    or not set(permission.get('write',[]))<=OUTPUTS):
                raise ValueError('reader may only write observation files; shop identity and no wallet required')
            runner=Path(__file__).with_name('evidence_runner.py')
            payload={'logic':args['logic'],'permission':permission,'latency_contract':latency}
            raw=json.dumps(payload)
            if len(raw)>200000:raise ValueError('reader source too large')
            digest=hashlib.sha256((raw+runner.read_text()+Path(__file__).with_name('safety_runner.py').read_text()).encode()).hexdigest()
            cache=self.root/'.local/evidence-checks'/f'{digest}.json'
            if cache.exists():return json.loads(cache.read_text())
            env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','TMPDIR')}
            process=subprocess.run([sys.executable,'-I',str(runner)],input=raw,capture_output=True,text=True,timeout=25,env=env)
            result=json.loads(process.stdout) if process.returncode==0 else {'passed':False,'error':'isolated reader runner failed'}
            result['source_digest']=digest
            save(cache,result)
            log=self.root/'logs/evidence-checks.jsonl';log.parent.mkdir(parents=True,exist_ok=True)
            with log.open('a') as f:f.write(json.dumps(dict(result,at=time.time()))+'\n')
            return result
        except (OSError,ValueError,TypeError,KeyError,subprocess.TimeoutExpired) as error:
            return {'passed':False,'error':str(error)[:400]}

    def installed(self,tool):
        if not tool:return None
        path=tool.get('dir')
        if path is None or not (Path(path)/'logic.py').is_file():return None
        return self.verify({'logic':(Path(path)/'logic.py').read_text(),'permission':tool['perm']})

    def history(self):
        """Find existing MODEL-authored historical source; do not install/restore it."""
        folder=self.root/'tools/.deprecated'
        paths=sorted(folder.glob('shop_evidence@*'),key=lambda p:int(p.name.rsplit('@',1)[-1]),reverse=True)
        from local_support import load_kit
        parser=load_kit().forge_runner.parse_permission
        for path in paths[:8]:
            try:
                record=json.loads((path/'forge.json').read_text())
                if any(hashlib.sha256((path/n).read_bytes()).hexdigest()!=digest for n,digest in record['sha256'].items()):continue
                permission=parser((path/'permission.yml').read_text()).get('permission',{})
                args={'logic':(path/'logic.py').read_text(),'permission':permission,'test':(path/'test.py').read_text()}
                if self.verify(args)['passed']:return dict(args,version=record.get('version'))
            except (OSError,ValueError,KeyError,TypeError):continue
        return None
