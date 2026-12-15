"""Read-only Root observations + same DB fixture copy verification; no live business mutation."""
import hashlib,json,pathlib,shutil,sqlite3,subprocess,sys
import checkout_closure as cc
import checkout_barrier as cbar
import test_checkout_closure as f
HERE=pathlib.Path(__file__).resolve().parent; ROOT=cc.ROOT
meta=json.loads((HERE/'CHECKOUT_BARRIER_PARENT_DB_COPY.json').read_text())
fixture=pathlib.Path(meta['scratch'])/'same-db-root-copy';fixture.mkdir(exist_ok=True)
protected=json.loads((HERE/'CHECKOUT_BARRIER_PROTECTED_BEFORE.json').read_text())
for rel in sorted(set(f.COPY)|set(protected)):
    dest=fixture/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/rel,dest)
fixture_db=fixture/cc.cb.DB_REL;fixture_db.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile(meta['copy'],fixture_db)
fixture_before=f.tree_hashes(fixture)
readiness={s:cc.inspect_pre_purchase(s,root=fixture,db_path=fixture_db) for s in cc.KNOWN if s!=cc.KIMCHI}
presale=cbar.presale_dryrun(f.SKU,root=fixture,db_path=fixture_db)
assert all(r['ready'] for r in readiness.values()),readiness
assert presale['purchase_allowed'] is False and presale['ready_for_sale'] is False
assert f.tree_hashes(fixture)==fixture_before
readback={rel:{'before':sha,'root_after':cc._sha_file(ROOT/rel),'copy':cc._sha_file(fixture/rel)} for rel,sha in protected.items()}
assert len(readback)==13 and all(x['root_after']==x['copy'] for x in readback.values())
baseline_drift={k:v for k,v in readback.items() if v['before']!=v['root_after']}
# Preserve the original baseline. Concurrent transport edits are NOT attributed to this worker.
# The 13-file copy proof is bound to the current read-back, not falsely to old bytes.
# Census is observational only. Establishing an approved live barrier and business writes are NOT attempted.
census=cbar.os_census()
generation=ROOT/'evaluation/forum-engagement-claude/generation.json'
owned=cbar._load_generation(generation)
active=[r for r in census['processes'] if r['pid']==owned['pid']]
block=cbar.classify(census,ROOT,owned,18940)
assert block,'An empty Root barrier finding is suspicious during active runtime'
# Template generated while owned identity is observable, but remains unapproved.
template=cbar.approval_template(ROOT,ROOT/cc.cb.DB_REL,generation)
assert template['approved'] is False
(HERE/'CHECKOUT_BARRIER_PARENT_APPROVAL_TEMPLATE.json').write_text(json.dumps(template,indent=2),encoding='utf-8')
cli=[]
for args in [['recover'],['reader-gate'],['proof']]:
    p=subprocess.run([sys.executable,'-B','checkout_barrier.py']+args,cwd=HERE,capture_output=True,text=True)
    cli.append({'argv':p.args,'exit_code':p.returncode,'output':json.loads(p.stdout)})
    assert 'refused' in cli[-1]['output']
out={'same_db_provenance':meta,'fixture_root':str(fixture),'fixture_db_sha256':cc._sha_file(fixture_db),
     'same_db_tables':sqlite3.connect(fixture_db).execute("select name from sqlite_master where type='table'").fetchall(),
     'protected_count':len(readback),'protected':readback,'historical_baseline_drift':baseline_drift,'fixture_business_bytes_unchanged':True,
     'generic3_readiness':readiness,'newsku_presale_dryrun':presale,
     'root_active_actor_observed':active,'barrier_blocking':block,'live_barrier_established':False,
     'unapproved_cli_denials':cli,'live_root_write':False,'live_pay_quote_jwt_forge_cron':False}
(HERE/'CHECKOUT_BARRIER_PARENT_COPY_PROOF.json').write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'protected':len(readback),'generic3_ready':all(x['ready'] for x in readiness.values()),
                  'newsku_purchase_allowed':presale['purchase_allowed'],'active_pid':[p['pid'] for p in active],
                  'barrier_blocked':bool(block),'same_db_fixture_unchanged':True},ensure_ascii=False))
