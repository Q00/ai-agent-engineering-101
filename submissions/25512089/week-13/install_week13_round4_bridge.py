"""Add a local-only Week 13 mock panel to an existing Round 4 mini app.
No market requests, wallet access, tool changes or agent restart.
"""
import argparse
from datetime import datetime
from pathlib import Path
import re
import shutil
import tempfile

MARK = '<script src="/week13_mock_bridge.js" defer></script>'
JS = r'''// Week 13 local mock bridge: no connection to market payments.
(() => {
  'use strict';
  // Hide entirely on the public tunnel. Use a different loopback hostname
  // for the mock backend, so Round 4 host cookies are not sent to it.
  if (!['127.0.0.1', 'localhost'].includes(location.hostname) || location.port !== '8800') return;
  const mockURL = location.hostname === '127.0.0.1' ? 'http://localhost:8813/' : 'http://127.0.0.1:8813/';
  if (document.getElementById('w13-local-open')) return;
  const button = document.createElement('button');
  button.id = 'w13-local-open'; button.type = 'button';
  button.textContent = 'Week 13 · Mock Payment';
  button.style.cssText = 'position:fixed;right:12px;bottom:90px;z-index:10000;padding:10px 14px;border:1px solid #64748b;border-radius:9px;background:#fff;color:#17252d;font:600 13px system-ui;cursor:pointer;box-shadow:0 2px 8px #0003';
  const dialog = document.createElement('dialog');
  dialog.id = 'w13-local-dialog'; dialog.setAttribute('aria-label','Week 13 mock payment');
  dialog.style.cssText = 'width:min(850px,94vw);height:min(820px,88vh);max-width:94vw;max-height:88vh;padding:12px;border:1px solid #94a3b8;border-radius:12px;background:white;color:#17252d;box-sizing:border-box;z-index:10001';
  const header = document.createElement('div'); header.style.cssText='display:flex;gap:10px;align-items:center;flex-wrap:wrap;font:14px system-ui';
  const title = document.createElement('strong'); title.textContent='Week 13 — local simulation only'; header.append(title);
  const link = document.createElement('a'); link.href=mockURL;link.target='_blank';link.rel='noopener noreferrer';link.referrerPolicy='no-referrer';link.textContent='Open separately'; link.style.color='#075985';header.append(link);
  const close = document.createElement('button');close.type='button';close.textContent='Close';close.style.marginLeft='auto';close.addEventListener('click',()=>dialog.close());header.append(close);
  const note = document.createElement('p');note.textContent='No wallet, live checkout or Round 4 credits are used. Start miniapp.py on port 8813 first.';note.style.cssText='font:13px system-ui;margin:10px 0';
  const frame = document.createElement('iframe');frame.title='Week 13 mock trade';frame.referrerPolicy='no-referrer';frame.setAttribute('sandbox','allow-scripts allow-same-origin allow-modals');frame.style.cssText='width:100%;height:calc(100% - 92px);min-height:220px;border:1px solid #cbd5e1;border-radius:8px;box-sizing:border-box';
  dialog.append(header,note,frame);document.body.append(button,dialog);
  button.addEventListener('click',()=>{if(!frame.getAttribute('src'))frame.src=mockURL;if(!dialog.open)dialog.showModal();});
})();
'''

def install(round4: Path, week13: Path):
    if not (round4/'agent.json').is_file():
        raise ValueError('Missing Round 4 agent.json; no changes made.')
    for f in ('miniapp.py','mock_payment.py','verify_trade.py','mandate.json','contract_schema.json'):
        if not (week13/f).is_file(): raise ValueError(f'Missing Week 13 file: {f}')
    app = round4/'app'; index = app/'index.html'; bridge = app/'week13_mock_bridge.js'
    if not index.is_file(): raise ValueError('Missing original Round 4 app/index.html')
    before = index.read_bytes(); html = before.decode('utf-8-sig')
    if not all(x in html for x in ('miniapp.js','viewport','manifest','theme-color','apple-touch-icon')):
        raise ValueError('Existing app does not match expected starter markers; no changes made.')
    if bridge.exists() and bridge.read_text(encoding='utf-8') != JS:
        raise ValueError('Conflicting bridge file; no changes made.')
    if MARK in html:
        if not bridge.exists(): raise ValueError('Existing marker but missing bridge; inspect manually.')
        print('PASS: Bridge already installed.'); return
    # Preserve all original bytes, including BOM and line endings.
    m = list(re.finditer(rb'</body\s*>',before,re.I)) or list(re.finditer(rb'</html\s*>',before,re.I))
    pos=m[-1].start() if m else len(before)
    after=before[:pos]+b'\n'+MARK.encode()+b'\n'+before[pos:]
    backup=Path(tempfile.mkdtemp(prefix='round4_week13_backup_'))/'index.html'
    shutil.copy2(index,backup)
    existed=bridge.exists()
    try:
        bridge.write_bytes(JS.encode('utf-8'))
        index.write_bytes(after)
        assert index.read_bytes().replace(b'\n'+MARK.encode()+b'\n',b'',1)==before
        assert bridge.read_text(encoding='utf-8')==JS
    except BaseException:
        shutil.copy2(backup,index)
        if not existed: bridge.unlink(missing_ok=True)
        raise
    print('PASS: Original Round 4 HTML preserved; local mock bridge added.')
    print('Backup:',backup)
    print('PASS: No changes to agent.json, tools, wallet, logs or kit.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--round4',type=Path,required=True)
    parser.add_argument('--week13',type=Path,required=True)
    a=parser.parse_args();install(a.round4,a.week13)
