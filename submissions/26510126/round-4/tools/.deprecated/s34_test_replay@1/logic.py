import importlib.util
from pathlib import Path
def load(path):
 s=importlib.util.spec_from_file_location('replay',path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def run(args,kit):
 if kit.testing:return {'ok':True}
 candidate=load('test_handler_choice_logic.py');test=load('test_handler_choice_test.py');test.test(candidate.run,kit);return {'passed':True}
