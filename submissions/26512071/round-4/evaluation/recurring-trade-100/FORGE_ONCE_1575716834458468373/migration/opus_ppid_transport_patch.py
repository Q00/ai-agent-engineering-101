import sys
from pathlib import Path
def sub(path, old, new):
    p = Path(path); s = p.read_text(encoding='utf-8')
    assert s.count(old) == 1, (path, old[:60]); p.write_text(s.replace(old, new), encoding='utf-8')
sub('parent_reload.py',
"         'pid_child_of_started_cmd': bool(new) and new.get('ppid') == start_pid,\n",
"         # verified descendant (a venv launcher inserts a redirector python between cmd.exe and the actor);\n"
"         # owned_tree only follows ppid links with non-decreasing birth, so pid reuse cannot fake membership\n"
"         'pid_descendant_of_started_cmd': bool(new) and start_pid in procs and new['pid'] != start_pid\n"
"             and new['pid'] in {t['pid'] for t in owned_tree(procs, start_pid)},\n")
sub('test_parent_reload.py',
"def procs(actor=True, worker=False, tunnel=True, actor_birth=pr.ACTOR_BIRTH, cmd=REL_CMD, new=None):",
"VENV_CMD = r'C:\\r\\.venv\\Scripts\\python.exe -s -u evaluation\\recurring-trade-100\\FORGE_ONCE_1575716834458468373\\launch_gated.py --run'\n\n\n"
"def procs(actor=True, worker=False, tunnel=True, actor_birth=pr.ACTOR_BIRTH, cmd=REL_CMD, new=None, redirector=None):")
sub('test_parent_reload.py',
"        p[7777] = dict({'pid': 7777, 'ppid': 4242, 'birth': NOW + 1, 'cmd': REL_CMD}, **new)\n",
"        p[7777] = dict({'pid': 7777, 'ppid': 4242, 'birth': NOW + 1, 'cmd': REL_CMD}, **new)\n"
"    if redirector is not None:          # cmd.exe 4242 -> .venv redirector 5000 -> actor 7777\n"
"        p[5000] = dict({'pid': 5000, 'ppid': 4242, 'birth': NOW + 0.7, 'cmd': VENV_CMD}, **redirector)\n"
"        p[7777]['ppid'] = 5000\n")
sub('test_parent_reload.py',
"                 'not_child_of_start': dict(post=procs(actor=False, new={'ppid': 1})),\n",
"                 'not_child_of_start': dict(post=procs(actor=False, new={'ppid': 1})),\n"
"                 'unrelated_matching_actor_sibling': dict(post=procs(actor=False, new={'ppid': 3})),\n"
"                 'redirector_not_under_start': dict(post=procs(actor=False, new={}, redirector={'ppid': 1})),\n"
"                 'redirector_pid_reuse_older_birth': dict(post=procs(actor=False, new={}, redirector={'birth': NOW + 0.1})),\n"
"                 'start_pid_gone': dict(post={k: v for k, v in procs(actor=False, new={}).items() if k != 4242}),\n")
sub('test_parent_reload.py',
"    def test_run_pin_after_reload_is_unverified(self):",
"    def test_apply_direct_and_intermediate_launcher_reloaded(self):\n"
"        for name, post in (('direct', procs(actor=False, new={})),\n"
"                           ('venv_redirector', procs(actor=False, new={}, redirector={}))):\n"
"            d = FakeDeps(post=post)\n"
"            rc, rec = self.run_apply(d)\n"
"            self.assertEqual((rc, rec['result']), (0, 'RELOADED'), (name, rec.get('verify')))\n"
"            self.assertTrue(rec['verify']['pid_descendant_of_started_cmd'], name)\n"
"            self.assertTrue(all(rec['verify'].values()), (name, rec['verify']))\n"
"            self.assertEqual(rec['readback']['new_actor']['pid'], 7777, name)\n"
"            self.assertEqual(len(d.starts), 1, name)\n"
"            self.order.clear()\n"
"            for f in (self.root / pr.RECEIPTS_REL).glob('RELOAD-CONSUMED-*'):\n"
"                f.unlink()\n\n"
"    def test_run_pin_after_reload_is_unverified(self):")