"""Scope/cleanup controls for staged runner encoding hook (no subprocesses)."""
from pathlib import Path
from types import SimpleNamespace
import unittest
import importlib.util
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('forge_utf8_runtime'), 'owned UTF-8 hook missing')
        global candidate
        import forge_utf8_runtime as candidate
        self.calls = []
        self.original = SimpleNamespace(run=lambda args,*a,**k:self.calls.append((args,a,k)) or 'unchanged-result',
                                        TimeoutExpired=RuntimeError)
        self.runner = Path(__file__).resolve().parent/'forge_runner.py'
        self.kit = SimpleNamespace(subprocess=self.original,RUNNER=self.runner)

    def test_exact_runner_and_all_request_kwargs_preserved(self):
        original_args = ['python','-I',str(self.runner),'tool','test']
        with candidate.installed(self.kit):
            self.assertEqual(self.kit.subprocess.run(original_args,input='{}',encoding='utf-8',timeout=5),'unchanged-result')
            self.assertIs(self.kit.subprocess.TimeoutExpired,RuntimeError)
        self.assertEqual(original_args,['python','-I',str(self.runner),'tool','test'])
        self.assertEqual(self.calls,[(['python','-I','-X','utf8',str(self.runner),'tool','test'],(),{'input':'{}','encoding':'utf-8','timeout':5})])
        self.assertIs(self.kit.subprocess,self.original)

    def test_other_commands_unchanged(self):
        commands = [['python','-I','unrelated.py'],['python','other.py'],'echo unrelated']
        with candidate.installed(self.kit):
            for args in commands:
                self.kit.subprocess.run(args)
        self.assertEqual([row[0] for row in self.calls],commands)

    def test_exception_cleanup(self):
        with self.assertRaisesRegex(ValueError,'synthetic'):
            with candidate.installed(self.kit):
                raise ValueError('synthetic')
        self.assertIs(self.kit.subprocess,self.original)

if __name__ == '__main__':
    unittest.main(verbosity=2)
