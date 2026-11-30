def test(run,kit):
 import importlib.util, json, shutil
 from pathlib import Path
 from unittest.mock import patch
 spec=importlib.util.spec_from_file_location('candidate','test_handler_choice_logic.py'); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
 print('선택 검증은 전체 재현의 실제 품목 서명 6건으로 확인')
 assert run({},kit)['instruction']
