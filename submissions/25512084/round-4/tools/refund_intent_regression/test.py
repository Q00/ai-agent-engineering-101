def test(run, kit):
    out=run({},kit)
    assert out['ok'] and out['production_changed'] is False
    rows={r['case']:r for r in out['cases']}
    assert rows['문의재현']['current_refund_reply'] and rows['문의재현']['current_calls_downstream']
    assert rows['복합요청']['candidate']=='refund' and not rows['복합요청']['candidate_allows_checkout_path']
    assert rows['정책과결제']['candidate']=='clarify_checkout'
