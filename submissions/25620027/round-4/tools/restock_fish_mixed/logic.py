from fractions import Fraction
from math import isfinite

def fish_expectation(units, evidence, now):
    if not isinstance(evidence,dict) or not -120<=now-evidence.get('at',0)<=3900:
        return None
    if not isinstance(units,list) or not units or any(not isinstance(u,dict) for u in units):
        return None
    ab=evidence.get('ab_net')
    c_net=evidence.get('c_net')
    if any(not isinstance(v,(int,float)) or not isfinite(v) for v in (ab,c_net)):
        return None
    sold,expired=evidence.get('c_sold'),evidence.get('c_expired')
    if any(type(v) is not int or v<0 for v in (sold,expired)):
        return None
    if any(type(u.get('cost')) is not int or u['cost']<=0 for u in units):
        return None
    p=Fraction(sold,sold+expired) if sold+expired>=4 else Fraction(2,5)
    lot_gas=Fraction(205,len(units))
    c_value=lambda row:p*Fraction(str(c_net))-(1-p)*(row['cost']+lot_gas)
    return sum(Fraction(str(ab)) if row['grade']!='C' else c_value(row) for row in units)

def fish_gate(units,evidence,now,enabled):
    if not enabled:
        return False,'fish_mixed_rollback_or_disabled'
    if sum(u['grade']=='C' for u in units)!=1 or len(units)<2:
        return False,'c_exception_requires_exactly_one_mixed'
    if any(not isinstance(u.get('expires_at'),(float,int)) or not isfinite(u['expires_at'])
           or u['expires_at']<=now for u in units):
        return False,'c_exception_evidence_invalid'
    expected=fish_expectation(units,evidence,now)
    if expected is None:
        return False,'fish_mixed_profit_unproven'
    return (True,None) if expected>0 else (False,'fish_mixed_profit_not_positive')

def run(args,kit):
    return {'policy':'fish mixed quote EV; no transaction'}
