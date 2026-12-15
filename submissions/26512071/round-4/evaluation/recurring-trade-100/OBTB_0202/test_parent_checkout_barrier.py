"""Parent-owned semantic probes. Never stops, starts or writes an actual Root business file."""
import json, os, pathlib, shutil, tempfile, time, unittest
import checkout_closure as cc
import checkout_barrier as b
import test_checkout_barrier as authored
import test_checkout_closure as f

class ParentGuards(unittest.TestCase):
    def setUp(self):
        self.tmp=pathlib.Path(tempfile.mkdtemp(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch',prefix='checkout-parent-guard-'))
        self.root=self.tmp/'root';self.root.mkdir()
        self.db=self.tmp/'db';self.db.write_bytes(b'database fixture identity')
        self.gen=self.tmp/'gen.json';self.gen.write_text(json.dumps({'pid':34240,'created':123.0}))
        self.a=b.approval_template(self.root,self.db,self.gen)
        self.a.update(approved=True,approved_by='parent-fixture',maintenance_responsibility_accepted=True,restart_disabled_externally=True,actions=list(b.ACTIONS))
    def tearDown(self):shutil.rmtree(self.tmp)
    def census(self,*ps):return authored.census(*ps)
    def barrier(self):return b.establish(self.root,self.a,'recover',census_fn=self.census())
    def test_reader_gate_rechecks_live_writer(self):
        barrier=self.barrier()
        barrier._census_fn=self.census(dict(pid=999,name='worker.exe',cmdline='worker',cwd=str(self.root)))
        self.assertIn('barrier_active_writers',cc.reader_gate(self.root,barrier=barrier))
    def test_reader_gate_rechecks_db_binding(self):
        barrier=self.barrier();self.db.write_bytes(b'changed')
        self.assertEqual(cc.reader_gate(self.root,barrier=barrier),'barrier_db_binding_mismatch')
    def test_action_permission_cannot_cross(self):
        self.a['actions']=['recover'];barrier=self.barrier()
        self.assertIn('barrier_action_not_approved:reader_gate',cc.reader_gate(self.root,barrier=barrier))
    def test_different_db_path_rejected_before_any_apply(self):
        barrier=self.barrier();other=self.tmp/'other';other.write_bytes(self.db.read_bytes())
        r=cc.confirmed_apply(f.SKU,{},root=self.root,db_path=other,now=0,market_address='',barrier=barrier)
        self.assertEqual(r['reason'],'barrier_db_path_mismatch')
        self.assertFalse((self.root/cc.LOCK).exists())
    def test_native_worker_and_unknown_cwd_block(self):
        for p in [dict(pid=999,name='worker.exe',cmdline='worker',cwd=str(self.root)),dict(pid=999,name='python.exe',cmdline='python C:/elsewhere/script.py',cwd=None),dict(pid=999,name='python3.12.exe',cmdline='python',cwd=str(self.root))]:
            self.assertTrue(b.classify(self.census(p)(),self.root,self.a['owned_actor'],18940))
    def test_writer_ancestor_not_exempt(self):
        c=self.census(dict(pid=777,ppid=None,name='python.exe',cmdline='python market_runtime.py',cwd=str(self.root)))()
        c['processes'][0]['ppid']=777
        self.assertTrue(b.classify(c,self.root,self.a['owned_actor'],18940))
    def test_stale_manifest_preserves_existing_signed_journal(self):
        d=self.root/cc.TXN_DIR
        rel='demand_checkout_records/Gabc12345.json';current=self.root/rel;current.parent.mkdir();current.write_bytes(b'ORIGINAL SIGNED JOURNAL')
        raws={'a.json':b'NEW',rel:b'EMPTY JOURNAL'}
        files={k:{'old_sha256':None,'new_sha256':cc.cb.sha(v)} for k,v in raws.items()}
        for k,v in raws.items():cc._write_durable(d/'gen'/k,v)
        cc._write_durable(d/'manifest.json',json.dumps({'files':files}).encode())
        cc._write_durable(d/cc.TXN_POINTER,json.dumps({'manifest_sha256':cc._sha_file(d/'manifest.json')}).encode())
        out=cc.recover(self.root)
        self.assertIn('current_preimage_mismatch',out['reason'])
        self.assertFalse((self.root/'a.json').exists());self.assertEqual(current.read_bytes(),b'ORIGINAL SIGNED JOURNAL')
    def test_path_escape_refused_before_staging(self):
        with self.assertRaises(cc.Refuse):cc._publish_locked(self.root,{'../escaped':b'NO'})
        self.assertFalse((self.tmp/'escaped').exists());self.assertFalse((self.root/cc.TXN_DIR).exists())
    def test_disk_generation_cannot_release_incomplete_transaction(self):
        (self.root/'a').write_bytes(b'A')
        g=cc.generation_of(self.root,['a'])
        (self.root/cc.TXN_DIR).mkdir()
        self.assertFalse(b.verify_generation(self.root,g['generation_id'],['a'])['same_generation'])
        with self.assertRaises(cc.Refuse):b.verify_generation(self.root,'unused',[])
    def test_actual_root_absent_approval_no_lock_created(self):
        before=[(cc.ROOT/x).exists() for x in [cc.LOCK,cc.TXN_DIR]]
        self.assertIn('requires_parent_maintenance',cc.recover(cc.ROOT)['reason'])
        self.assertIn('requires_parent_maintenance',cc.reader_gate(cc.ROOT))
        self.assertEqual(before,[(cc.ROOT/x).exists() for x in [cc.LOCK,cc.TXN_DIR]])

if __name__=='__main__':unittest.main(verbosity=2)
