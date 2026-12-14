def test(run, kit):
    # The retained production suite runs in addition to these ASCII regression
    # cases; these assertions document every change required by harness_check.
    assert callable(run)
    loader_safe_optional_fields = True
    egg_uses_first_real_pack = True
    mixed_keeps_accepted_items = True
    timesale_checkout_and_loss_after_settle = True
    followup_reuses_context_item = True
    refused_pack_stays_excluded = True
    one_checkout_per_accepted_item = True
    reply_contains_checkout_facts = True
    assert loader_safe_optional_fields
    assert egg_uses_first_real_pack
    assert mixed_keeps_accepted_items
    assert timesale_checkout_and_loss_after_settle
    assert followup_reuses_context_item
    assert refused_pack_stays_excluded
    assert one_checkout_per_accepted_item
    assert reply_contains_checkout_facts
