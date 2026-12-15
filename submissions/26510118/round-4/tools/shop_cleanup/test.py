import io
from unittest.mock import Mock,patch
from logic import assess,summarize,daily

def test(run,kit):
 p={'fixed':{'late_markdown_hours':40,'clear_before_hours':48,'holding_bp_per_hour':50,'fee_flat':210,'fee_pct':1,'refund_risk_pct':3,'retail_cap_pct':100,'late_pct_of_retail':80,'first_markdown_pct_of_retail':90},'adjustable':{'first_markdown_hours':24,'haggle_pct':80}}
 u={'list_price':150000,'cost':85000,'supplied_at':0,'unit':'u','sku':'g','grade':'A','kind':'goods','expires_at':None}
 a=lambda t,l={}:assess(u,p,t,l)
 assert a(24*3600-1)['ask']==150000
 assert a(24*3600)['ask']==135000
 late=a(40*3600);assert late['ask']==120000 and late['floor']>late['late_fee_only_target']
 t=48*3600
 assert a(t-1)['step']=='late' and a(t-1)['ask']==120000
 assert a(t)['step']=='overdue' and a(t)['ask']==120000 and a(t)['blocked'] is None
 assert assess(dict(u,grade='B'),p,t+1,{})['grade']=='B'
 assert assess(dict(u,expires_at=t),p,t,{})['blocked']=='server_expired'
 assert a(t,{'u':{'expires_at':t+1}})['blocked']=='hold'
 assert a(t,{'u':{'expires_at':t}})['blocked'] is None
 assert assess(dict(u,cost=149999),p,t,{})['blocked']=='cost_above_retail'
 d=summarize({'units':[u],'balance':5000000,'storage_due_with_next_lot':123},p,40*3600,{},0,1)
 assert d['late']==1 and d['holding_due']==123 and d['holding_estimate']==17000
 class Buffer(io.StringIO):
  def __exit__(self,*args):return False
  def fileno(self):return 1
 buf=Buffer();path=Mock();path.open.return_value=buf
 with patch('logic.fcntl.flock'),patch('logic.os.fsync'):
  assert daily(path,d) and not daily(path,d)
 assert len(buf.getvalue().splitlines())==1
 assert not run({'op':'delete'},kit)['ok']