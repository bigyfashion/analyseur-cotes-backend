import http.server, re
src=open('/home/claude/work/v13/pwa/_headers').read()
csp=re.search(r'Content-Security-Policy: (.+)',src).group(1).strip().replace("connect-src 'self'","connect-src 'self' http://localhost:3070")
class H(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Content-Security-Policy",csp); self.send_header("X-Frame-Options","DENY"); self.send_header("X-Content-Type-Options","nosniff")
        super().end_headers()
    def log_message(self,*a): pass
http.server.ThreadingHTTPServer(("127.0.0.1",8099),lambda *a,**k:H(*a,directory="/home/claude/work/v13/pwa",**k)).serve_forever()
