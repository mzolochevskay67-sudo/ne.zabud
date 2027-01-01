"""Serve only the local HTML file, never the directory."""
import webbrowser,threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
origin='http://127.0.0.1:49328'
class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Host')!='127.0.0.1:49328' or self.path!='/':
            self.send_error(404)
            return
        data=Path(__file__).with_name('index.html').read_bytes()
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers();self.wfile.write(data)
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',49328),Page) as server:
        print(origin)
        threading.Timer(.5,webbrowser.open,args=[origin]).start()
        try:server.serve_forever()
        except KeyboardInterrupt:pass
