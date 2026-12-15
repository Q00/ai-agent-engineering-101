"""Use a private output directory to exercise the worker twice without touching evidence."""
import runner as r, time, json, tempfile, pathlib, shutil, statistics
root=pathlib.Path(tempfile.mkdtemp(dir=r.HERE,prefix='roundtrip-'))
r.C=root
for k,p in list(r.INPUTS.items()):
    if p.parent.name=='learning' or k=='episodes':
        r.INPUTS[k]=root/p.name
        if k=='episodes': shutil.copyfile(p,r.INPUTS[k])
a=r.run()
r.save(a)
b=r.run()
assert not b['events']
r.save(b)
assert not b['analysis']
assert len((root/'analyses.jsonl').read_text().splitlines())==1
assert len((root/'predictions.jsonl').read_text().splitlines())==1
print('idempotent',a['total_ms'],b['total_ms'],len(a['events']),len(b['events']))
print('coverage',a['memory']['ledger_at'],time.time())
import effect
effect.C=root
effect.report(int(time.time())-3600,3600)
