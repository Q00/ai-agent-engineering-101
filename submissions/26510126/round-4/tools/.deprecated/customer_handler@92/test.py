import importlib.util

def test(run,kit):
 spec=importlib.util.spec_from_file_location('customer_urgent_test','test_handler_choice_test.py')
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 mod.test(run,kit)
