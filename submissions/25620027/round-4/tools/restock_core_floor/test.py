from logic import evaluate_fish_score, FISH
def test(run,kit):
    rows=[{'sku':s,'bought_cost_credits':1000,'expiry_cost_credits':99,
           'net_credits':1,'short_fish_expiry_cost_credits':0} for s in FISH]
    card={'schema':2,'window_h':6,'reliable':True,'rows':rows}
    assert 'reason' not in evaluate_fish_score(card,FISH)
    rows[0]['expiry_cost_credits']=102
    assert evaluate_fish_score(card,FISH)['reason']=='fish_expiry_capital_ratio'
    rows[0]['expiry_cost_credits']=1
    rows[0]['net_credits']=-3
    assert evaluate_fish_score(card,FISH)['reason']=='fish_combined_net_negative'
    assert evaluate_fish_score({**card,'reliable':False},FISH) is None
