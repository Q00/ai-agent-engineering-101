import importlib.util

def run(args,kit):
 spec=importlib.util.spec_from_file_location('customer_impl','customer_handler_v93_impl.py')
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 return mod.run(args,kit)
