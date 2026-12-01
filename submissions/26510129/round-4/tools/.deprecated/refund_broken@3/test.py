def test(run,kit):
 d=run.__globals__['decide']; o='o-test'; s={'order':o,'shop':'https://ours','warranty_hours':72}; b={'order':o,'hours_after_sale':4}
 assert d(o,s,b,{'https://ours'},[])[0]
 assert not d(o,s,b,{'https://other'},[])[0]
 assert not d(o,dict(s,warranty_hours=24),dict(b,hours_after_sale=30),{'https://ours'},[])[0]
 assert not d(o,s,b,{'https://ours'},[{'order':o}])[0]
 assert not d(o,s,None,{'https://ours'},[])[0]
 chk=run.__globals__['checksum']
 assert chk('0x52908400098527886e0f7030069857d2e4169ee7','297c1ba3882c3eb45bc8970bdb323ffa98749993835ebfa9b4150ee83081da79')=='0x52908400098527886E0F7030069857D2E4169EE7'
