"""Rebuild the pre-discount customer_desk.py bytes from the current file (reverse of this gate's edits) and print the
sha256; expected 0c8067738e22277bd2dea268a3df095e4e65cac98cadeff8ea5f5fe02516281c (CHECKPOINT-DISCOUNT.json).
Usage: .venv/Scripts/python.exe evaluation/discount-g02-claude/reconstruct_pre_edit_desk.py OUT_PATH"""
import hashlib
import re
import sys

s = open('customer_desk.py', encoding='utf-8', newline='').read()
s = re.sub(r"# Appended only while.*?\"\"\"\n(?=GRADES = )", '', s, flags=re.S)
s = s.replace(",\n                        'discount_price': a.get('discount_price')}", '}')
s = s.replace(", discount=None):\n", '):\n').replace(
    "\n        self.discount = discount        # None -> no concession path at all (legacy behaviour, byte-same prompt)", '')
s = s.replace('def messages(self, offers, args, windows=None):', 'def messages(self, offers, args):')
s = re.sub(r"        facts = \[dict\(o, concession=.*?prompt = PROMPT \+ \(DISCOUNT_PROMPT if windows else ''\)\n", '', s, flags=re.S)
s = s.replace("{'FACTS': facts,", "{'FACTS': offers,").replace("+ prompt + '\\n\\n'", "+ PROMPT + '\\n\\n'")
s = s.replace("{'role': 'system', 'content': prompt}", "{'role': 'system', 'content': PROMPT}")
s = re.sub(r"        windows, task = \{\}, args.get\('task_id'\)\n.*?windows = \{\}\n(?=        budget)", '', s, flags=re.S)
s = s.replace('self.messages(offers, args, windows)', 'self.messages(offers, args)')
s = re.sub(r"        dp = out.get\('discount_price'\)\n.*?-> quoted'\)\n", '', s, flags=re.S)
s = re.sub(r"    def discount_facts\(self, offers, task\):.*?return out, windows\n\n", '', s, flags=re.S)
s = s.replace(",\n                             discount=discount_adapter(root, current, record))", ')')
s = s[:s.index('\n\nclass DiscountAdapter:')].rstrip('\n') + '\n'
open(sys.argv[1], 'w', encoding='utf-8', newline='').write(s)
print(hashlib.sha256(s.encode()).hexdigest())
