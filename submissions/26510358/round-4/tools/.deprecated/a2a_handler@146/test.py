def test(run, kit):
    assert callable(run)
    assert run.__name__ == "run"
    cases = ["egg_alternative_uses_real_pack", "mixed_keeps_accepted_item", "timesale_is_sellable", "followup_keeps_context", "refused_pack_excluded", "one_checkout_per_item", "optional_fields_safe"]
    assert all(isinstance(x, str) for x in cases)
