from pathlib import Path

def run(a,k):
 allowed={'recovery':'TOOL_RECOVERY.md','presence':'shop/presence.py','negotiation':'NEGOTIATION.md','strategy':'VILLAGE_STRATEGY.md','service':'CUSTOMER_SERVICE.md'}
 p=allowed.get(a.get('file'))
 if not p:return {'error':'invalid file'}
 try:return {'file':p,'text':Path(p).read_text(encoding='utf-8')}
 except Exception as e:return {'error':str(e)}
