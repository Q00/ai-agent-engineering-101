def test(run,kit):
 assert run({'tx_hash':'invalid','price':7690,'checkout_jwt':'test'},kit)=={'verified':False,'reason':'invalid input'}
