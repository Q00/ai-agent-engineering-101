import os,sys,subprocess,pathlib,json,re,hashlib
O=pathlib.Path(__file__).resolve().parent
H=O.parents[1];R=H.parents[3]
env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','PYTHONHOME') and not k.startswith('__PYVENV')}
for k in ('TMP','TEMP','TMPDIR'):env[k]='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch'
argv=[str(R/'.venv/Scripts/python.exe'),'-X','utf8','-s',str(O/'test_boot_cli.py'),'-v']
p=subprocess.run(argv,cwd=O,env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
(O/'INDEPENDENT_BOOT.stdout.txt').write_text(p.stdout,encoding='utf8')
(O/'INDEPENDENT_BOOT.stderr.txt').write_text(p.stderr,encoding='utf8')
t=(O/'regressions/00.stderr.txt').read_text(encoding='utf8')
ids=re.findall(r'^(test\S+) \(([^)]+)\) \.\.\.',t,re.M)
rec={'argv':argv,'cwd':str(O),'exit':p.returncode,'regression_distinct_test_ids':len(set(ids)),'regression_tests_summary':re.findall(r'Ran \d+ tests[^\n]*|^OK$|^FAILED.*',t,re.M),'regression_original_exit':json.loads((O/'REGRESSION_RESULT.json').read_text())['runs'][0]['exit'],'acceptance_complete':False,'required_cmd_run_chain_exercised':False,'production_deployed':False}
before=json.loads((O/'protected_before.json').read_text())
rec['changed_protected']=[k for k,v in before.items() if not pathlib.Path(k).is_file() or hashlib.sha256(pathlib.Path(k).read_bytes()).hexdigest()!=v]
rec['source_manifest_matches']={k:hashlib.sha256((H.parent/pathlib.Path(k)).read_bytes()).hexdigest()==v for k,v in json.loads((O/'SOURCE_MANIFEST.json').read_text())['sources'].items() if k.startswith('SALE_NATIVE_OPUS_20261201')}
rec['original_hmc_sha256']=hashlib.sha256((H.parent/'hold_maintenance.py').read_bytes()).hexdigest()
rec['actual_db_sha256']=hashlib.sha256((R/'.kit/recurring_trade_100_v1.sqlite3').read_bytes()).hexdigest()
(O/'INDEPENDENT_VERDICT.json').write_text(json.dumps(rec,indent=2),encoding='utf8')
print(json.dumps(rec))
