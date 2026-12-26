"""Public Vercel function. Keep the wire contract in server.Handler."""
from judge_http import Handler

class handler(Handler):
    def setup(self):
        # Vercel manages the inbound connection and its timeout.
        from http.server import BaseHTTPRequestHandler
        BaseHTTPRequestHandler.setup(self)

    def do_POST(self):
        self.path = '/judge'
        super().do_POST()

    def do_GET(self):
        self.reply(200, {'service':'TraceJudge','version':'0.6.0','method':'POST /judge'})
