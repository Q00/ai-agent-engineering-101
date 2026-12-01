    if core and not uncertain and all(w in name for w in re.findall(r'냉장|냉동|찌개용|구이용|볶음용|국거리|국내산|무항생제',t)) and (not weights):
     generic_match.append(u)
