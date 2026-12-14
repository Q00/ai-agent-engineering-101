from logic import ranked_post, paired_reply, PRIORITY

def test(run,kit):
    now=1795762800
    def row(sku,name,price,unit):
        return {'sku':sku,'name':name,'kind':'food','grade':'B','price':price,
                'expires_at':now+10800,'category':'식품>곡물','unit':unit}
    egg=row(PRIORITY[0],'유정란 20구',7490,'egg')
    kimchi=row(PRIORITY[1],'총각김치 2kg',9900,'kimchi1')
    tea=row(PRIORITY[5],'둥굴레차 60포',7000,'tea')
    rows=[egg,kimchi,{**kimchi,'unit':'kimchi2'},tea]
    policy={'starts_at':now-3600}
    even=ranked_post(rows,{},now,{},None,None,trial=policy)
    odd=ranked_post(rows,{},now+3600,{},None,None,trial=policy)
    assert '계란 20구(Gab7c8b3d) B등급\n' in even and '7,490원' not in even
    assert '총각김치 2kg(G02f9f99c) B등급 9,900원' in even[:240]
    assert '둥굴레차' in even.splitlines()[2] and '\n계란' not in odd
    assert '함께 살 수 있는' in paired_reply(egg,rows)
    assert '함께 살 수 있는' not in paired_reply({**egg,'category':'식품>계란'},rows)
    assert run({'row':{'name':'계란 20구'}},kit)['name']=='계란 20구'
