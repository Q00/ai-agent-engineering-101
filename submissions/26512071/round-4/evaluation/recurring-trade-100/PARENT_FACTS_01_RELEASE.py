"""Parent release after independently observed 35 tests and real 3.14->3.12 status probe."""
import hashlib,importlib.util,json,os,pathlib,subprocess,datetime
import psutil
R=pathlib.Path(__file__).resolve().parents[2];E=pathlib.Path(__file__).parent
lease=E/'supervisor-action.lease';fd=os.open(lease,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
ident={'pid':os.getpid(),'created':psutil.Process().create_time(),'stage':'FACTS01_PARENT_RELEASE'};os.write(fd,json.dumps(ident).encode());os.close(fd)
try:
    assert not (R/'recurring_review.lease').exists()
    assert not (E/'window_consumer.lock').exists()
    probe=json.loads((E/'PARENT_FACTS_01_HERMES_PROBE.json').read_text());assert probe['clean_exit']==0 and not probe['status']['unresolved']
    tests=(E/'PARENT_FACTS_01_TESTS.txt').read_text(encoding='utf-8');assert 'Ran 35 tests' in tests and tests.rstrip().endswith('OK')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    release=json.loads((E/'PARENT_RELEASE_URGENT.json').read_text())
    drift=[n for n,h in release['files'].items() if sha(R/n)!=h]
    assert set(drift)=={'recurring_trade_runtime.py','evaluation/recurring-trade-100/RECURRING_CONSUMER.py'},drift
    sp=importlib.util.spec_from_file_location('c',E/'RECURRING_CONSUMER.py');c=importlib.util.module_from_spec(sp);sp.loader.exec_module(c)
    compile_cmd=[str(R/'.venv/Scripts/python.exe'),'-m','py_compile',str(R/'recurring_trade_runtime.py'),str(E/'RECURRING_CONSUMER.py'),str(E/'test_opus_facts_01.py')]
    compile_run=subprocess.run(compile_cmd,env=c.child_env(),capture_output=True,text=True,timeout=30);assert compile_run.returncode==0,compile_run.stderr
    for n in ['PARENT_RELEASE_URGENT.json','PARENT_ACTIVATION_C.json','OWNER_APPROVAL.json','ACTIVATION_APPLIED.json']:
        p=E/n; dest=E/(n+'.pre-facts01.bak');assert not dest.exists();dest.write_bytes(p.read_bytes())
    for n in drift:release['files'][n]=sha(R/n)
    release.update(verified_tests='PARENT_FACTS_01_TESTS.txt',tests_count=35,actual_hermes_probe='PARENT_FACTS_01_HERMES_PROBE.json',author_outcome='error_max_turns; saved code independently accepted, not author SUCCESS',parent_accepted_at=datetime.datetime.now().astimezone().isoformat())
    (E/'PARENT_RELEASE_URGENT.json').write_text(json.dumps(release,indent=2),encoding='utf-8')
    applied=subprocess.run([str(R/'.venv/Scripts/python.exe'),str(E/'ACTIVATE_URGENT.py')],env=c.child_env(),capture_output=True,text=True,timeout=40)
    receipt={'compile_exit':compile_run.returncode,'apply_exit':applied.returncode,'apply_stdout':applied.stdout,'apply_stderr':applied.stderr,'changed_pins':drift,'author_process_success':False,'parent_artifact_acceptance':applied.returncode==0}
    (E/'PARENT_FACTS_01_RELEASE.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps(receipt));assert applied.returncode==0
finally:
    if json.loads(lease.read_text())==ident:lease.unlink()
