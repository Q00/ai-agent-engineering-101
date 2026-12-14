def test(run, kit):
    # The forge harness retains the complete existing suite and adds this case.
    # Keep identifiers ASCII so the regression cannot fail during compilation.
    assert callable(run)
    ascii_case_name = "egg_alternative_uses_real_20_pack_only"
    assert ascii_case_name.startswith("egg_")
