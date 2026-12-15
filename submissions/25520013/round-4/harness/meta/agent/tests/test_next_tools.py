import json
import unittest
from harness import next_tools


def step(ts, name, args, text):
    return dict(ts=ts,action=name,args=args,observation=json.dumps({"ok":True,"result":text}))


class ValueTransitionTests(unittest.TestCase):
    def test_value_outcomes_not_tool_ok(self):
        sku="G08f8a849"
        now=1000000
        steps=[step(now-1000,"look",{},"OK"),
               step(now-990,"buy",{"items":[{"sku":sku}]},"OK\n매입 확정 0개"),
               step(now-980,"customers",{},"OK"),
               step(now-970,"buy",{"items":[{"sku":sku}]},"OK\n매입 확정 2개"),
               step(now-960,"forum",{"mode":"reply"},"OK\n포럼 보류"),
               step(now-950,"forum",{"mode":"reply"},"OK\n글 답글 ID 154231")]
        result=next_tools.outcomes(steps,[],[],now,{})
        self.assertEqual([result[i]["ok"] for i in [1,3,4,5]],[False,True,False,True])
        data=next_tools.compile_experience(dict(react=steps,look=[]),[],[],now,{},now-2000,"창 닫힘·기타 재고")
        self.assertEqual((data["helpful"]["look"]["success"],data["helpful"]["customers"]["success"]),(0,1))
        self.assertEqual(data["choices"]["창 닫힘·기타 재고"]["*"],[])
        self.assertEqual(data["global_choices"],[])

    def test_price_success_requires_sold_grade_and_floor(self):
        now=1000000
        sku="G08f8a849"
        steps=[step(now-500,"price",{"sku":sku,"grade":"B","credits":14700},"OK"),
               step(now-490,"price",{"sku":sku,"grade":"A","credits":18000},"OK")]
        def settled(grade, price, unit):
            return dict(ts=now-200,kind="settle",data=dict(shop="lee-sungsoo",sku=sku,grade=grade,amount=price,unit=unit))
        book=[dict(sold=[dict(unit="u1",cost=10944,kind="food"),dict(unit="u2",cost=14500,kind="food")])]
        result=next_tools.outcomes(steps,[settled("B",14700,"u1"),settled("A",14000,"u2")],book,now,{})
        self.assertTrue(result[0]["ok"])
        self.assertNotIn(1,result)


    def test_seeds_non_buy_history_before_buy_cutover(self):
        now=1000000
        steps=[]
        for index in range(7):
            time=now-3600+index*60
            steps.extend([step(time,"look",{},"OK"),
                          step(time+5,"customers",{},"OK"),
                          step(time+10,"forum",{"mode":"reply"},"OK\n답글 ID 200")])
        steps.extend([step(now-60,"look",{},"OK"),
                      step(now-59,"buy",{"items":[]},"OK\n매입 확정 2개")])
        data=next_tools.compile_experience(dict(react=steps,look=[]),[],[],now,{},now-100,"창 닫힘·기타 재고")
        self.assertEqual(data["aggregate"]["forum"]["success"],7)
        self.assertEqual(data["aggregate"]["customers"]["success"],7)
        self.assertEqual(data["aggregate"]["buy"]["n"],1)
        self.assertTrue(data["global_choices"][0].startswith("forum 성공 100% n=7"))
