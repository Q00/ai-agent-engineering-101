"""Serve the isolated homework mini app on 127.0.0.1:8813. Standard library only."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path

from lab import LampLab

ROOT=Path(__file__).resolve().parent


def handler_for(lab, port):
    class Handler(BaseHTTPRequestHandler):
        def send(self,status,data,kind='application/json; charset=utf-8'):
            body=data if isinstance(data,bytes) else json.dumps(data).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.end_headers();self.wfile.write(body)

        def do_GET(self):
            if self.path=='/':self.send(200,(ROOT/'app/index.html').read_bytes(),'text/html; charset=utf-8')
            elif self.path=='/api/state':self.send(200,lab.view())
            else:self.send(404,{'error':'Not found'})

        def do_POST(self):
            if self.path!='/api/action':self.send(404,{'error':'Not found'});return
            origin=self.headers.get('Origin')
            if origin and origin not in (f'http://127.0.0.1:{port}',f'http://localhost:{port}'):
                self.send(403,{'error':'Use the local homework page'});return
            try:
                length=int(self.headers.get('Content-Length',0))
                if not 0<length<=4096:raise ValueError('Invalid request size')
                args=json.loads(self.rfile.read(length))
                if not isinstance(args,dict):raise ValueError('Expected a JSON object')
                self.send(200,lab.action(args.get('action'),args.get('text','')))
            except (ValueError,TypeError,KeyError) as error:self.send(400,{'error':str(error)})

        def log_message(self,format,*args):
            print(format % args,flush=True)
    return Handler


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8813)
    parser.add_argument('--resume',help='Existing verified settled/refunded log, relative to this homework folder')
    args=parser.parse_args()
    # Bind before creating a session so a duplicate launch does not create a fake
    # abandoned negotiation record.
    server=HTTPServer(('127.0.0.1',args.port),BaseHTTPRequestHandler)
    lab=LampLab.resume(ROOT,args.resume) if args.resume else LampLab(ROOT)
    server.RequestHandlerClass=handler_for(lab,args.port)
    print(f'Homework mini app: http://127.0.0.1:{args.port}/',flush=True)
    print(f'Append-only record: {lab.path.relative_to(ROOT)}',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:print('Stopped. Existing records preserved.',flush=True)
    finally:server.server_close()


if __name__=='__main__':main()
