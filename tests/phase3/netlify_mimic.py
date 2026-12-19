# Imite Netlify: applique _headers (tous) et _redirects (liste blanche: 404 hors liste, 200 simule pour les chemins prevus).
import http.server, re, sys
root=sys.argv[1]
def lire():
    blocs={}; cur=None
    for l in open(root+"/_headers"):
        if l.startswith("#") or not l.strip(): continue
        if not l.startswith(" "): cur=l.strip(); blocs[cur]=[]
        else: k,v=l.strip().split(": ",1); blocs[cur].append((k,v))
    return blocs
B=lire(); R=[l.split()[0] for l in open(root+"/_redirects") if l.strip() and not l.startswith("#")]
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s,*a,**k): super().__init__(*a,directory=root,**k)
    def end_headers(s):
        p=s.path.split("?")[0]
        for pat,hs in B.items():
            if pat=="/*" or pat==p or (pat.endswith("/*") and p.startswith(pat[:-1])):
                for k,v in hs: s.send_header(k,v)
        super().end_headers()
    def do_GET(s):
        p=s.path.split("?")[0]
        if p.startswith(("/oddsapi","/sportsdb")):
            ok=any(r==p or (r.endswith("/*") and p.startswith(r[:-1])) for r in R)
            s.send_response(200 if ok else 404); s.send_header("Content-Type","application/json"); s.end_headers(); s.wfile.write(b"{}"); return
        super().do_GET()
    def log_message(s,*a): pass
http.server.ThreadingHTTPServer(("127.0.0.1",8098),H).serve_forever()
