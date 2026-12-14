// Week 13 local mock bridge: no connection to market payments.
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
