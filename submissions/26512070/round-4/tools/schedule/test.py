def test(run,kit):
 r=run({'tools':[{'tool':'reservation_release','every':300,'args':{}},{'tool':'shop_presence','every':300,'args':{'op':'card'}},{'tool':'archive_market','every':300,'args':{'max_pages':1}},{'tool':'forum_archive','every':300,'args':{'mode':'new','max_batches':1}}]},kit)
 assert r['ok'] and len(r['tools'])==4
