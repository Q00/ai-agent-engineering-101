def test(run, kit):
    import time
    def U(sku='S1', grade='C', total=1000, age=0, exp=None):
        return {'units': [{'sku': sku, 'grade': grade, 'unit': 'u-1', 'expires_at': exp, 'supplied_at': time.time() - age}],
                'total': total, 'quote': 'Q1',
                'pay': {'to': '0xabc', 'wei': 1000 * 10**15, 'data': '0xdead'}}
    assert run({'sku': '', 'grade': 'C', 'sale_price': 3000}, kit)['reason'] == 'invalid_args'
    assert run({'sku': 'S1', 'grade': 'C', 'sale_price': 1000, '_quote_override': U(total=1000)}, kit)['reason'] == 'price_too_high'
    bad = U(); bad['pay']['wei'] = 5
    assert run({'sku': 'S1', 'grade': 'C', 'sale_price': 5000, '_quote_override': bad}, kit)['reason'] == 'bad_pay_terms'
    assert run({'sku': 'S1', 'grade': 'C', 'sale_price': 5000, '_quote_override': U(age=5000)}, kit)['reason'] == 'quote_too_old'
    assert run({'sku': 'S1', 'grade': 'C', 'sale_price': 5000, '_quote_override': U(exp=time.time()+3600)}, kit)['reason'] == 'shelf_too_short'
    assert run({'sku': 'S1', 'grade': 'C', 'sale_price': 5000, '_quote_override': U(sku='OTHER')}, kit)['reason'] == 'unit_mismatch'
    ok = run({'sku': 'S1', 'grade': 'C', 'sale_price': 5000, 'dry_run': True, '_quote_override': U(total=1000)}, kit)
    assert ok['ok'] and ok.get('dry_run') and ok['total'] == 1000 and ok['cap'] == 5000 - 50 - 210 - 500
