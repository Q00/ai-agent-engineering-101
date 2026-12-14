import os

def run(args,kit):
 p='tools';return {'files':os.listdir(p),'agent':os.listdir(p+'/shop_agent') if os.path.isdir(p+'/shop_agent') else []}
