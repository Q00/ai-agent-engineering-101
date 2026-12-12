"""Standalone local demonstration mini app. No live trading or wallet access."""
import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from mock_payment import ROOT, Trade, negotiate, load_mandate, route_payment

PAGE='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Week 13 Mock Mini App</title><style>body{font:16px system-ui;max-width:700px;margin:40px auto;padding:16px;color:#17252d}input,button{font:inherit;padding:9px;margin:5px}pre{white-space:pre-wrap;background:#f1f5f7;padding:16px}button{cursor:pointer}</style><h1>Week 13: Mock trade</h1><p>Local simulation only. No wallet or real funds.</p><label>Seller <input id="seller" value="chanarun"></label><label>Budget <input id="budget" type="number" value="10000" min="1"></label><p><button onclick="negotiate()">Negotiate</button><button onclick="pay()">Route & pay</button><button onclick="refund()">Refund</button></p><pre id="out">Start with Negotiate.</pre><script>
let id=null,decision=null;const out=document.getElementById('out');async function call(path,data){let r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});let j=await r.json();if(!r.ok)throw Error(j.error);out.textContent=JSON.stringify(j,null,2);return j;}async function negotiate(){try{let j=await call('/negotiate',{seller:document.getElementById('seller').value,budget:Number(document.getElementById('budget').value)});id=j.id;decision=j.decision}catch(e){out.textContent=e.message}}async function pay(){try{let approval=decision==='confirm'?window.confirm('Approve mock payment?'):null;await call('/pay',{id,approval})}catch(e){out.textContent=e.message}}async function refund(){try{await call('/refund',{id})}catch(e){out.textContent=e.message}}
</script></html>'''

class Handler(BaseHTTPRequestHandler):
    def reply(self, data, code=200):
        raw=json.dumps(data,ensure_ascii=False).encode();self.send_response(code);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.path!='/': self.send_error(404);return
        raw=PAGE.encode();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_POST(self):
        start=time.monotonic(); intervention=None; outcome='failed'
        try:
            data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if self.path=='/negotiate':
                proposal=negotiate(data['seller'],data['budget']); mandate=load_mandate();trade=Trade(proposal,mandate,self.server.log_path);self.server.trades[trade.id]=trade
                result={'id':trade.id,'agreement':proposal['agreement'],'messages':proposal['messages'],'decision':route_payment(trade.wrapper,mandate),'contract':trade.wrapper}
            elif self.path=='/pay':
                trade=self.server.trades[data['id']]; decision=route_payment(trade.wrapper,trade.mandate); approval=data.get('approval')
                if decision=='confirm': intervention={'ts':time.time(),'reason':'payment routing','approved':approval}
                receipt=trade.pay(approval);result={'state':trade.state,'balances':trade.ledger.balances(),'receipt':receipt}
            elif self.path=='/refund':
                trade=self.server.trades[data['id']]; receipt=trade.refund();result={'state':trade.state,'balances':trade.ledger.balances(),'receipt':receipt,'check':'Seller and user balances restored; original entries preserved'}
            else: raise ValueError('unknown action')
            outcome='aborted' if result.get('state')=='cancelled' else 'adopted';self.reply(result)
        except (ValueError,KeyError,TypeError) as e: self.reply({'error':str(e)},400)
        finally:
            p=self.server.recorder_path;p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('a',encoding='utf-8') as f:f.write(json.dumps({'ts':time.time(),'attempt':self.path,'iteration_seconds':round(time.monotonic()-start,3),'outcome':outcome,'human_intervention':intervention})+'\n')

def make_server(port=8813, log_path=None, recorder_path=None):
    server=HTTPServer(('127.0.0.1',port),Handler);server.trades={};server.log_path=log_path or ROOT/'logs'/'miniapp_trade.jsonl';server.recorder_path=recorder_path or ROOT/'logs'/'miniapp_recorder.jsonl';return server
if __name__=='__main__':
    with make_server() as server:
        print('Open http://127.0.0.1:8813 (mock only). Ctrl+C to stop.',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
