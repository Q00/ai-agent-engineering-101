"""Parent fixture transport: actual SDK.forge/test uses the SAME shared envelope as FakeRPC fixtures.
This is an INERT SCHEMA FIXTURE, never official market business-artifact generation or procurement.
"""
from pathlib import Path
import sys,os,json,hashlib,unittest
S=Path(__file__).resolve().parent;R=S.parents[2]
sys.dont_write_bytecode=True
sys.path[:0]=[str(S/'candidate'),str(S),str(R),str(R.parents[2]/'scripts/round4'),str(S.parent)]
import test_wiring_candidate
import scope_launch_candidate as L
prior=S.parent/'SCOPE_EXPANSION_1575830041672032368'
old=L.REL;L.REL=str(S.relative_to(R)).replace('\\','/');L.ALLOWLIST=tuple(x.replace(old,L.REL) for x in L.ALLOWLIST)
import scope_forge_gate as fg
fg.LIVE=fg.GateConfig(prior/'gate_state/live',prior/'PARENT_RUN_ACCEPTANCE.json',prior/'PARENT_CORRECTION_ADMISSION.json','live')
import selftest_fix.test_sdk_forge_selftest as sdk
import automation_parallel as ap
expected=ap.exec_result('test_ok',test=True)
assert ap.validate_exec_result(expected)==[]
sdk.LOGIC='def run(args, kit):\n    return '+repr(expected)+'\n'
old_assert="assert run({'probe': 'sdk-native-positive'}, kit) == {'ok': True, 'harmless': True, 'echo': 'sdk-native-positive'}"
assert sdk.TEST.count(old_assert)==1
sdk.TEST=sdk.TEST.replace(old_assert,"assert run({'probe': 'sdk-native-positive'}, kit) == "+repr(expected))
with (S/'PARENT_SDK_SHARED_SCHEMA_POSITIVE.txt').open('w',encoding='utf-8') as stream:
 result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(sdk.ForgeSelftest))
out={'named_positive':'SDK_FORGE_SHARED_ENVELOPE_AND_FAKE_RPC_V1','tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'success':result.wasSuccessful(),'sdk_actual_forge_runner':True,'canonical_pay_is_mock':True,'business_artifact_success':False,'expected_shared_envelope':expected,'schema_problems':ap.validate_exec_result(expected),'sdk_fixture_logic_sha256':hashlib.sha256(sdk.LOGIC.encode()).hexdigest(),'fake_rpc_positive_reference':'test_automation_parallel.SharedExecutor.test_real_flow_positive_then_cadence_and_unknown'}
(S/'SDK_SHARED_SCHEMA_POSITIVE.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print(json.dumps(out));sys.exit(0 if result.wasSuccessful() else 1)
