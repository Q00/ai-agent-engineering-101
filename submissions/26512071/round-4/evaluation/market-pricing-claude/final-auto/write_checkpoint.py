import json,hashlib,pathlib,sys,time
D,TS=sys.argv[1:]
h=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
files=['tools/publish_shop_card/logic.py','tools/publish_shop_card/permission.yml','tools/publish_shop_card/test.py','tools/publish_shop_card/forge.json',
 'tools/.deprecated/publish_shop_card@27/logic.py','evaluation/price-and-demand-claude/frozen-card-publisher.py',
 'evaluation/market-pricing-claude/frozen-publisher26.py','price_reader.py',
 'evaluation/market-pricing-claude/test_display_consumers.py','evaluation/market-pricing-claude/parent_legacy_compat.py',
 'evaluation/market-pricing-claude/temporary-prices-20261126T104451/kimchi_price_policy.json','kimchi_price_policy.json']
c={'schema':'checkpoint-final-auto-v1','written_at':int(time.time()),'owner_message_id':'1575334508662751293',
 'native_correction':{'tool':'publish_shop_card','version':28,'forge_attempts_used':1,'request':D+'/forge-publisher28.txt',
   'response':D+'/forge-publisher28-a1-response.json','diff_vs_v27':'+C/CH constants; +nested frozen-card-publisher rawSHA check before frozen26 exec and before any httpx call; permission.yml only version/replaces',
   'author':'actual market AI via operator_client.py (generation only)'},
 'test_changes':{'test_display_consumers.py':'publisher pin rebound v27->v28; v27 override that expected the defect (one /api/inventory GET) removed so inherited zero-network assertion runs; added tampered+missing subtests',
   'parent_legacy_compat.py':'test_desk_route fixture root gets exact pre-temporary 7500 policy bytes; historical test sources unchanged',
   'originals_preserved':[D+'/test_display_consumers.pre-v28.py',D+'/parent_legacy_compat.pre-v28.py',D+'/PARENT_LEGACY_COMPAT_RESULT.pre-v28.json','evaluation/market-pricing-claude/PARENT_LEGACY_COMPAT_TESTS.txt']},
 'results':{'py_compile':'rc=0','snapshot+origin':'21 OK','consumers+checkout+real_sdk':'22 OK','runtime+display':'79 OK (first run: 65 pin failures; after rebinding: 1 override failure; final OK)','legacy_compat':'127 OK (was 126/127)'},
 'logs':sorted(p.as_posix() for p in pathlib.Path(D).glob(TS+'-*')),
 'sha256':{f:h(f) for f in files},
 'live_untouched':{'kimchi_price_policy.price':json.load(open('kimchi_price_policy.json',encoding='utf-8'))['price'],'no_publish_buy_jwt_refresh_restart':True},
 'status':'native correction forged and tests green; handoff pending'}
pathlib.Path('evaluation/market-pricing-claude/CHECKPOINT-FINAL-AUTO.json').write_text(json.dumps(c,indent=1,ensure_ascii=False),encoding='utf-8')
print(json.dumps(c['sha256'],indent=0))
