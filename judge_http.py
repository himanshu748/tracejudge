"""TraceJudge request handler. No network clients, tool execution or payload logs."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from judge import MAX_BODY, Invalid, judge, strict


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def reply(self, code, body):
        raw = json.dumps(body,allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        if self.path!='/judge':
            return self.reply(404, {'error':'Unknown path'})
        if self.headers.get_content_type()!='application/json':
            return self.reply(415, {'error':'Use application/json'})
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:
            return self.reply(400, {'error':'Single content length required'})
        try:
            n = int(self.headers['Content-Length'])
            if not 0<n<=MAX_BODY:
                return self.reply(413, {'error':'Invalid body size'})
            payload = self.rfile.read(n)
            if len(payload)!=n:
                raise Invalid("Incomplete body")
            request = strict(payload.decode('utf-8'))
        except (ValueError, TimeoutError):
            return self.reply(400, {'error':'Invalid JSON body'})
        try:
            self.reply(200,judge(request))
        except Invalid as exc:
            self.reply(422,{'error':str(exc)})


if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()
