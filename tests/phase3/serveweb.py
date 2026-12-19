# Serveur statique de test: la racine est relue a chaque requete (fichier webroot.txt) pour simuler un nouveau deploiement Netlify.
import http.server, re, sys
import os
def csp_pour(root):
    src=""
    if os.path.exists(root+"/_headers"):
        m=re.search(r'Content-Security-Policy: (.+)',open(root+"/_headers").read()); src=m.group(1).strip() if m else ""
    if not src and os.path.exists(root+"/netlify.toml"):
        m=re.search(r'Content-Security-Policy\s*=\s*"(.+)"',open(root+"/netlify.toml").read()); src=m.group(1).strip() if m else ""
    return src.replace("connect-src 'self'","connect-src 'self' http://localhost:3081 http://localhost:3082") if src else ""
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self,*a,**k):
        root=open('/tmp/audtests/webroot.txt').read().strip(); self.csp=csp_pour(root)
        super().__init__(*a,directory=root,**k)
    def end_headers(self):
        self.csp and self.send_header("Content-Security-Policy",self.csp); self.send_header("X-Frame-Options","DENY"); self.send_header("X-Content-Type-Options","nosniff")
        if self.path.split("?")[0] in ("/sw.js","/index.html","/app.js","/app2.js","/"): self.send_header("Cache-Control","no-cache")
        super().end_headers()
    def log_message(self,*a): pass
http.server.ThreadingHTTPServer(("127.0.0.1",8099),H).serve_forever()
