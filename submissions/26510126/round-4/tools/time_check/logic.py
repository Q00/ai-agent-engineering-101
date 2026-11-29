import datetime,time

def run(args,kit):
 now=time.time(); z=datetime.timezone(datetime.timedelta(hours=9))
 return {'now':now,'values':[{'epoch':x,'kst':datetime.datetime.fromtimestamp(x,z).isoformat(),'hours_left':(x-now)/3600} for x in args.get('epochs',[])]}
