units=[u for u in inv.get('units',[]) if all(w in u.get('name','') for w in re.findall(r'경북|경남|전남|전북|충남|충북|제주|강원|부사|홍로|아오리',t)) and True]
