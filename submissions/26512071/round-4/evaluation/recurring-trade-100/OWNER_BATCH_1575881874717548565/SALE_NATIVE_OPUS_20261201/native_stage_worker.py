"""Fresh-process native private staging worker. Runs unchanged Root price_snapshot propose/replay on the fixed private
stage inputs only; no actor credentials, no Root publication, no hold unwrap. Writes only PROPOSAL inside the stage.
argv: mode(propose|replay) stage_dir; stdin: {"now":int,"aliases":[str]} (propose) or {"aliases":[str]} (replay).
"""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
import price_snapshot as ps

def main():
 mode,stage=sys.argv[1],Path(sys.argv[2]).resolve()
 if mode not in('propose','replay')or stage.parent.name!='stages'or stage.is_symlink()or not stage.is_dir():raise SystemExit(2)
 req=json.loads(sys.stdin.read(1<<20));aliases=req['aliases']
 if not(isinstance(aliases,list)and all(isinstance(a,str)for a in aliases)):raise SystemExit(2)
 bounds=ps.strict_load(str(stage/ps.BOUNDS));ledger=ps.strict_load(str(stage/'ledger_input_private.json'))
 inv=ps.strict_load(str(stage/'authenticated_inventory_private.json'))
 if mode=='propose':
  now=req['now'];
  if type(now)is not int:raise SystemExit(2)
  out={'proposal':ps.propose(str(stage),bounds,ledger,inv,now,aliases)}
 else:
  generation=ps.strict_load(str(stage/ps.PROPOSAL)).get('generated_at')
  if type(generation)is not int:raise SystemExit(2)
  fw=ps.firewall(bounds,ledger['rows'],inv['raw']['units'],generation,aliases)
  native=ps.run_native(ps.native_args(bounds,fw,generation,ledger),ps.served_inventory(inv['raw']))
  accepted,_=ps.guard(bounds,fw,native,ledger,inv,generation)
  out={'native':native,'accepted':accepted}
 sys.stdout.write(json.dumps(out,sort_keys=True))

if __name__=='__main__':main()
