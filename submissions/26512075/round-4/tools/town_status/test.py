from logic import pick

def test(run,kit):
 assert pick({'shops':[{'name':'other'},{'name':'mine','alive':True}]},'mine')['found']==[{'name':'mine','alive':True}]
 assert pick({'shops':[]},'mine')['found']==[]
 assert pick({},'mine')['error']=='invalid_response'
