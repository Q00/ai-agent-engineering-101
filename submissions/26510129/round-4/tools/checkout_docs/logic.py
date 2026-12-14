import httpx
def run(args,kit):
 c=httpx.get(kit.market+'/entities/clearing/.well-known/agent-card.json').json()
 d=httpx.get(kit.market+'/ROUND4.md').text
 return {'card':c,'lines':[d[max(0,i-400):i+1200] for i in [d.find('warranty_hours'),d.find('checkout_jwt')]]}
