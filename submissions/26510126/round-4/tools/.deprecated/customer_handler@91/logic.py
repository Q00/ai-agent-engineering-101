import importlib.util

def run(args,kit):
 spec=importlib.util.spec_from_file_location('customer_urgent_impl','test_handler_choice_logic.py')
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 return mod.run(args,kit)
