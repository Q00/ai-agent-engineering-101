"""Synthetic tools only. No market connection, customer data, or production writes."""
import ast
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import harness_diagnostics as diag
import harness_tool_linter as lint


def check(src,allowed=(),name="sample"):
    return diag.scan_source(name,ast.parse(src),allowed)


class Static(unittest.TestCase):
    def test_atomic_names_and_subdirectory_boundary(self):
        code="""import os
SNAP='app/control/sales.json'
TMP=SNAP+'.tmp'
def run():
    with open(TMP,'x') as f: f.write('{}')
    os.replace(TMP,SNAP)
    open(SNAP,'r')
    open('app/controller/y','r+')
"""
        issues=check(code,["app/control/shop.json","app/control/shop.json.tmp"])["findings"]
        self.assertEqual([(i["line"],i["path"]) for i in issues],
                         [(5,"app/control/sales.json.tmp"),(6,"app/control/sales.json"),(8,"app/controller/y")])
        self.assertEqual(len(check(code,["APP\\control"])["findings"]),1)
        self.assertEqual(check(code,["app"])["findings"],[])
        self.assertEqual(len(check("open('../data/d','w')",["."])["findings"]),1)

    def test_constants_helpers_and_unknowns(self):
        src="""from pathlib import Path
DIR=Path('data')
def save(path):
    path.write_text('ok')
def run(args):
    save(DIR / 'known.json')
    open(args['unknown'],'w')
    Path('missing').open(mode='a')
    open('read_only')
"""
        report=check(src,["data"])
        self.assertEqual(report["unresolved"],[7])
        self.assertEqual(set(report["writes"]),{"data/known.json","missing"})
        self.assertEqual(report["findings"][0]["path"],"missing")

    def test_distinguish_handling(self):
        for exc,body in [("FileExistsError","pass"),("FileNotFoundError","return None"),
                         ("Exception","raise"),("Exception","return {'ok':False}"),
                         ("Exception","logger.exception('error')")]:
            self.assertEqual(check(f"def run():\n try: f()\n except {exc}: {body}")["findings"],[])
        result=check("try: open('d','w')\nexcept Exception: pass\n",["d"])
        self.assertEqual(result["findings"][0]["severity"],"warning")
        self.assertEqual(check("def run():\n try: f()\n except: return {}")["findings"][0]["severity"],"info")

    def test_shared_append_and_overwrite(self):
        def share(a,b,path="data/cache"):
            return list(diag.shared_writes({"supply_batch@v5":check(f"open('{path}','{a}')"),
                                            "supply_stock":check(f"open('{path}','{b}')")}))[0]
        self.assertEqual(share("w","a")["severity"],"warning")
        self.assertEqual(share("a","a")["severity"],"info")
        self.assertTrue(share("a+b","a+b","market_input/owner_goods_usage.jsonl")["intentional"])
        self.assertFalse(share("w","a","market_input/owner_goods_usage.jsonl")["intentional"])

    def test_forge_test_reports_without_writing_or_blocking(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            tool=root/"demo"
            tool.mkdir()
            (tool/"permission.yml").write_text("name: demo\npermission:\n  write: [demo.json]\n")
            (tool/"logic.py").write_text("def run(args,kit):\n open('other.json','w')\n")
            (tool/"test.py").write_text("def test(run,kit): return True\n")
            runner=Path(__file__).with_name("forge_runner.py")
            cmd=[sys.executable,"-I","-B","-X","utf8",str(runner),str(tool),"test"]
            proc=subprocess.run(cmd,input=json.dumps({"root":str(root)}),text=True,
                                encoding="utf8",capture_output=True,check=True)
            report=json.loads(proc.stdout.split("@@forge-result@@ ")[-1])
            self.assertTrue(report["ok"])
            self.assertIn("other.json",report["harness_feedback"][0])
            self.assertFalse((root/"other.json").exists())
