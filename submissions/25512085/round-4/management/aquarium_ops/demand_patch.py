"""Adjust only the unpinned auto queue. Eligibility/pack checks and supply authorizations stay in v5."""
from release import source, change, W, install
PIN = "f2e6b3a3db3d821ccc3ce1a2aeab2d3916d3a56a2168a20f1e57ba46139e17a6"


def risk_adjust(kind, cost, profit, hours, buyers, refusals, sales, own, forecast):
    """6h carrying cost for goods. Use observed expiry as a stress scenario, not a probability."""
    import math
    if kind == "goods" and cost >= 100000:
        return None
    if forecast is not None and forecast <= 0:
        return None
    unit = min(profit, forecast) if forecast is not None else profit
    carry = math.ceil(cost * .005 * 6) if kind == "goods" else 0
    spoilage = math.ceil(cost * .05) if kind == "food" and hours <= 48 and not own else 0
    adjusted = unit - carry - spoilage
    if adjusted <= 0 or (buyers <= refusals and not own):
        return None
    # No speculative short-life trial without a second signal.
    if kind == "food" and hours <= 48 and not (sales or own or buyers - refusals >= 2):
        return None
    return adjusted


def candidate():
    import inspect
    code = source(W/"restock_demand_review.py", PIN)
    code = change(code, "def build(project, predicted, shops, radar, ledger, now):",
                  inspect.getsource(risk_adjust) + "\n\ndef build(project, predicted, shops, radar, ledger, now):")
    code = change(code, '        leaf=ix.leaves.get(row["market_category"],{})',
                  '''        projected=pred.get("expected_unit_profit_6h")
        projected=projected if type(projected) in (float,int) else None
        own_sales=len(settlements.get(sku, ()))
        adjusted=risk_adjust(kind,cost,profit,h,buyers,rejected,sales,own_sales,projected)
        if adjusted is None:
            return None,"예상 손실·고가 보관·단기 수요 근거 부족"
        leaf=ix.leaves.get(row["market_category"],{})''')
    code = change(code,'+min(20,profit/150)+min(5,h/100))',
                  '+min(20,adjusted/150)+min(5,h/100)+min(12,own_sales*4)+min(5,predicted_count/10))')
    code = change(code,'target=2 if kind=="food" and buyers-rejected>=3 else 1',
                  'target=2 if kind=="food" and h>48 and buyers-rejected>=3 and (own_sales or sales>=3) else 1')
    code = change(code, '"est_net_margin":profit,','"est_net_margin":profit,"risk_adjusted_margin":adjusted,')
    code = change(code, "신규 A등급 가정 순마진 +{profit:,}/개","A등급 추정 +{profit:,} · 위험 반영 +{adjusted:,}/개")
    return code


def deploy(apply=False):
    install(W/"restock_demand_review.py",candidate(),PIN,apply=apply)
