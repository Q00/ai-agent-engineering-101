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
    def test_group_atomic_write_log_and_nested_errors_without_losing_evidence(self):
        code="""import os
def save(path,tmp):
    with open(tmp,'w') as f: f.write('data')
    os.replace(tmp,path)
def run():
    path='app/market-control/sales_inventory_snapshot.json'
    try:
        open(path+'.tmp','x')
        os.replace(path+'.tmp',path)
    except Exception:
        try:
            with open('logs/error.log','a') as f: f.write('failure')
        except Exception: pass
    try: open('logs/checkout_audit.jsonl','a')
    except Exception: pass
    try: save('reserved_units.json','reserved_units.json.tmp')
    except Exception: pass
"""
        def scan(src):
            s=check(src,["logs","reserved_units.json","reserved_units.json.tmp"])
            repeated=diag.finding("repeated","high","sample",12,"error","inspect",
                                  source="logs/error.log",error_type="PermissionError",count=117)
            items=s["findings"]+[repeated]
            groups=diag.cause_groups(items,{"sample":s})
            self.assertCountEqual([k for g in groups for k in g["members"]],[i["id"] for i in items])
            return groups
        groups=scan(code)
        self.assertEqual([len(g["members"]) for g in groups],[5,1,1])
        self.assertEqual([g["title"] for g in groups],["재고 스냅샷 저장 권한 불일치",
            "결제서 감사 기록 저장 누락 위험","예약 정보 저장 누락 위험"])
        self.assertEqual([g["id"] for g in groups],[g["id"] for g in scan("\n\n"+code)])
        # A generic journal with other writers is not proof of the same cause.
        ambiguous=scan(code+"\nopen('logs/error.log','a')")
        self.assertEqual(len(ambiguous[0]["members"]),3)
        self.assertEqual(len(ambiguous[-1]["members"]),1)

    def test_keep_unrelated_writes_and_ambiguous_handlers_separate(self):
        s=check("try:\n open('left','w')\n open('right','w')\nexcept Exception: pass")
        other=check("open('left','w')",name="other")
        items=s["findings"]+other["findings"]
        groups=diag.cause_groups(items,{"sample":s,"other":other})
        self.assertEqual([len(g["members"]) for g in groups],[1,1,1,1])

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
        self.assertEqual(share("a","a")["severity"],"warning")
        locked=check("with open('market_input/owner_goods_usage.jsonl','a+b') as h:\n msvcrt.locking(h.fileno(),msvcrt.LK_NBLCK,1)")
        self.assertTrue(list(diag.shared_writes({"supply_stock":locked,"supply_batch@v5":locked}))[0]["intentional"])
        self.assertFalse(share("a+b","a+b","market_input/owner_goods_usage.jsonl")["intentional"])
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
            (tool/"test.py").write_text("def test(run,kit): return run({},kit)\n")
            proc=subprocess.run(cmd,input=json.dumps({"root":str(root)}),text=True,
                                encoding="utf8",capture_output=True,check=True)
            report=json.loads(proc.stdout.split("@@forge-result@@ ")[-1])
            self.assertFalse(report["ok"])
            self.assertIn("PermissionError",report["error"])
            self.assertIn("other.json",report["harness_feedback"][0])
            self.assertFalse((root/"other.json").exists())


class Periodic(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.folder=self.root/"tools"/"demo"
        self.folder.mkdir(parents=True)
        self.logs=self.root/"logs"
        self.logs.mkdir()
        self.logic=self.folder/"logic.py"
        self.logic.write_text("open('logs/x.log','a')\nopen('bad.tmp','x')\n")
        self.perm=self.folder/"permission.yml"
        self.perm.write_text("permission:\n  write: [logs/x.log, good]\n")
        self.now=1800000000
        import os
        for path in (self.logic,self.perm):
            os.utime(path,(self.now-7200,self.now-7200))

    def run_scan(self,prev=None):
        from unittest.mock import patch
        with patch("time.time",return_value=self.now):
            return lint.lint_all_tools(self.root,previous=prev)["diagnostics"]

    def test_file_errors_and_auto_clear(self):
        log=self.logs/"x.log"
        log.write_text("".join(f"{self.now-n} snapshot refresh failed: PermissionError\n"
                               for n in [1,20,40,7500,90000]))
        first=self.run_scan()
        self.assertEqual(first["counts"],dict(permission=1,suppressed=0,repeated=1,shared=0))
        self.assertEqual(len(first["groups"]),2)
        issue=next(i for i in first["findings"] if i["kind"]=="repeated")
        self.assertEqual(issue["count"],3)
        self.assertEqual(issue["line"],1)
        self.assertEqual(self.run_scan(first)["cleared"],[])
        stamp=lint.source_stamp(self.root)
        self.perm.write_text("permission:\n  write: [logs/x.log, bad.tmp]\n")
        import os
        os.utime(self.perm,(self.now,self.now))
        self.assertNotEqual(stamp,lint.source_stamp(self.root))
        second=self.run_scan(first)
        self.assertFalse(second["findings"])
        self.assertEqual(second["groups"],[])
        self.assertEqual(len(second["cleared"]),2)
        self.assertEqual(self.run_scan(second)["cleared"],second["cleared"])
        self.now+=86401
        self.assertFalse(self.run_scan(second)["cleared"])

    def test_runtime_grouping_privacy_and_exclusions(self):
        rows=[]
        for i in range(3):
            for result in (dict(ok=False,error="secret_customer_1 code "+str(i)),
                           dict(blocked="closed"),dict(error="429"),dict(rate_limited=True)):
                rows.append(dict(ts=self.now-i,action="demo",observation=json.dumps(result)))
        (self.logs/"react.jsonl").write_text("bad\n"+"\n".join(map(json.dumps,rows)))
        d=self.run_scan()
        self.assertNotIn("secret_customer_1",json.dumps(d))
        repeats=[i for i in d["findings"] if i["kind"]=="repeated"]
        self.assertEqual([r["count"] for r in repeats],[3])
        self.assertEqual(repeats[0]["file"],"logs/react.jsonl")

    def test_shared_change_and_activation(self):
        first=self.run_scan()
        ptr=self.root/"tools/.active/demo.json"
        ptr.parent.mkdir()
        ptr.write_text('{"name":"demo","bundle_sha":"../outside"}')
        pending=self.run_scan(first)
        self.assertEqual(pending["partial"],["demo"])
        self.assertFalse(pending["cleared"])
        self.assertEqual(pending["groups"][0]["members"],[first["findings"][0]["id"]])
        folder=self.root/"tools/.versions/demo"/("a"*64)
        folder.mkdir(parents=True)
        (folder/"logic.py").write_text("open('good','w')")
        (folder/"permission.yml").write_text(self.perm.read_text())
        ptr.write_text(json.dumps(dict(name="demo",version=9,bundle_sha="a"*64)))
        active=self.run_scan(pending)
        self.assertFalse(active["findings"])
        self.assertEqual(len(active["cleared"]),1)
        other=self.root/"tools"/"other"
        other.mkdir()
        for path in ("logic.py","permission.yml"):
            (other/path).write_bytes((folder/path).read_bytes())
        issue,=self.run_scan(active)["findings"]
        self.assertEqual(issue["kind"],"shared")
        self.assertEqual([v["tool"] for v in issue["sites"]],["demo@v9","other"])

    def test_log_formats_and_io_helpers(self):
        self.assertIsNone(diag.log_error("2026-12-14 13:00:00 OK"))
        self.assertEqual(diag.log_error('{"ts":1200000000000,"level":"ERROR","message":"demo"}'),(1200000000,"demo"))
        self.assertIsNotNone(diag.log_error("[2026-12-14 13:00:00] failed: TimeoutError"))
        code="""def save(path):
    open(path,"w")
def run():
    try: save("x")
    except Exception: pass
    client.opener.open(request,timeout=5)
"""
        report=check(code,["x"])
        self.assertFalse(report["unresolved"])
        self.assertEqual(report["findings"][0]["severity"],"warning")
