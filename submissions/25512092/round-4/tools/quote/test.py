def test(f,k):
    assert f({'customer_key':'D','query':'사과','_inventory':[{'unit':'q','sku':'Q','name':'사과 2kg','grade':'A','cost':1000,'list_price':3000}]},k)['ok']