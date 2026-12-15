"""Read-only source hash baseline + consistent same-live-DB SQLite backup to task scratch."""
import hashlib,json,os,pathlib,sqlite3,tempfile
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[2]
BATCH=HERE.relative_to(ROOT).as_posix()
rels=['tools/generic_sku_checkout/logic.py','tools/generic_sku_checkout/permission.yml','tools/generic_sku_checkout/forge.json','tools/.deprecated/generic_sku_checkout@6/logic.py','evaluation/price-and-demand-claude/frozen-checkout-v9.py','price_reader.py','price_snapshot.py','frozen/adaptive_price_refresh@4.logic.py']+[BATCH+'/'+x for x in ['owner_batch.py','native_transport.py','batch_cli.py','batch_capture.py','decision_transport_launch.py']]
assert len(rels)==13 and len(set(rels))==13
scratch=pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')
scratch.mkdir(parents=True,exist_ok=True)
out=pathlib.Path(tempfile.mkdtemp(prefix='checkout-barrier-parent-',dir=scratch))
manifest={r:hashlib.sha256((ROOT/r).read_bytes()).hexdigest() for r in rels}
(HERE/'CHECKOUT_BARRIER_PROTECTED_BEFORE.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
src=ROOT/'.kit/recurring_trade_100_v1.sqlite3'
dst=out/'same-db-copy.sqlite3'
ro=sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True)
backup=sqlite3.connect(dst)
ro.backup(backup)
integrity=backup.execute('pragma integrity_check').fetchone()[0]
counts={r[0]:backup.execute('select count(*) from "'+r[0]+'"').fetchone()[0] for r in backup.execute("select name from sqlite_master where type='table' and name like 'batch_%'").fetchall()}
ro.close();backup.close()
record={'source':str(src),'source_access':'mode=ro sqlite backup; active DB is not immutable byte snapshot','copy':str(dst),'scratch':str(out),'copy_sha256':hashlib.sha256(dst.read_bytes()).hexdigest(),'integrity_check':integrity,'batch_table_counts':counts,'protected_count':len(manifest),'no_live_business_write':True}
(HERE/'CHECKOUT_BARRIER_PARENT_DB_COPY.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps(record,indent=2))
