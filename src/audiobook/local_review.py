"""Common loopback transport for local book review pages."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import sys

from .core import Error, Store, dumps


class Request(BaseHTTPRequestHandler):
    def handle(self):
        self.connection.settimeout(10)
        self.store = Store(self.server.state_root)
        try:
            super().handle()
        finally:
            self.store.db.close()

    def log_message(self,*args):
        pass

    def reply(self,status,data,media='application/json; charset=utf-8',**headers):
        self.send_response(status)
        self.send_header('Content-Type',media)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        for name,value in headers.items():
            self.send_header(name,value)
        self.end_headers()
        self.wfile.write(data)

    def json(self,status,value):
        self.reply(status,dumps(value).encode('utf-8'))

    def route(self):
        if self.headers.get('Host')!=self.server.address or not self.path.startswith(self.server.prefix):
            raise Error('review_address','Open the loopback URL printed by Hamr.')
        return self.path[len(self.server.prefix):]

    def read_json(self):
        if self.headers.get('Origin')!='http://'+self.server.address:
            raise Error('review_origin','Submit decisions from this job’s review page.')
        size = int(self.headers.get('Content-Length','0'))
        if not 0<size<=8192 or self.headers.get_content_type()!='application/json':
            raise ValueError
        value = json.loads(self.rfile.read(size))
        if not isinstance(value,dict):
            raise ValueError
        return value


class Server(ThreadingHTTPServer):
    def handle_error(self,request,address):
        if not isinstance(sys.exception(),(BrokenPipeError,ConnectionResetError)):
            super().handle_error(request,address)


def server(store,request, *, server_class=Server):
    httpd = server_class(('127.0.0.1',0),request)
    httpd.state_root = store.root
    httpd.address = f'127.0.0.1:{httpd.server_port}'
    httpd.prefix = '/'+secrets.token_urlsafe(24)+'/'
    return httpd,'http://'+httpd.address+httpd.prefix


def serve(httpd,url):
    with httpd:
        print(f'Open the local review in your browser.\n{url}\nPress Ctrl-C to close it.',flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
