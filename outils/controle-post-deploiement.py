#!/usr/bin/env python3
"""Controle d'un site Netlify deja publie (lecture seule, aucune ecriture).
Usage: python3 controle-post-deploiement.py https://analyseur-cotes-de-paris.netlify.app [version attendue, ex: v26.14]"""
import sys, re, urllib.request, urllib.error, json
base = sys.argv[1].rstrip("/"); attendue = sys.argv[2] if len(sys.argv) > 2 else None
ok = ko = 0
def get(path, method="GET"):
    rq = urllib.request.Request(base + path, method=method, headers={"User-Agent": "controle-post-deploiement"})
    try:
        with urllib.request.urlopen(rq, timeout=30) as r: return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e: return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()
def chk(nom, cond, info=""):
    global ok, ko
    ok += bool(cond); ko += not cond
    print(("PASS " if cond else "FAIL ") + nom + ("" if cond or not info else " | " + str(info)[:160]))
s, h, body = get("/"); page = body.decode("utf-8", "replace")
chk("la page d'accueil repond 200 en HTTPS", s == 200 and base.startswith("https://") or base.startswith("http://localhost"), s)
for k, v in {"x-content-type-options": "nosniff", "x-frame-options": "DENY", "referrer-policy": "no-referrer", "cross-origin-opener-policy": "same-origin", "cross-origin-resource-policy": "same-origin"}.items():
    chk(f"en-tete {k} = {v}", h.get(k) == v, h.get(k))
csp = h.get("content-security-policy", "")
chk("CSP presente: scripts 'self' seulement, connect-src limite, frame-ancestors none", "script-src 'self';" in csp and "'unsafe-inline'" not in csp.split("style-src")[0] and "connect-src 'self' https://*.onrender.com" in csp and "frame-ancestors 'none'" in csp, csp[:120])
chk("HSTS present (HTTPS seulement)", base.startswith("http://localhost") or "max-age=" in h.get("strict-transport-security", ""), h.get("strict-transport-security"))
chk("Permissions-Policy present", "camera=()" in h.get("permissions-policy", ""))
m = re.search(r'<small id="ver">(v[\d.]+)</small>', page)
chk("version affichee" + (f" = {attendue}" if attendue else ""), bool(m) and (not attendue or m.group(1) == attendue), m and m.group(1))
for f in ("/app.js", "/app2.js", "/sw.js"):
    s2, h2, _ = get(f); chk(f"{f}: 200 et Cache-Control no-cache", s2 == 200 and "no-cache" in h2.get("cache-control", ""), (s2, h2.get("cache-control")))
s3, _, b3 = get("/sw.js"); cache = re.search(rb'const CACHE = "([^"]+)"', b3); chk("sw.js: nom de cache en accord avec la version", bool(cache) and (not m or cache.group(1).decode() == "cotes20-" + m.group(1).replace(".", "-")), cache and cache.group(1))
for p in ("/manifest.json", "/icon-192.png", "/icon-512.png"): chk(f"{p}: 200", get(p)[0] == 200)
# relais: liste blanche. Les chemins non prevus ne doivent PAS etre transmis.
for p in ("/oddsapi/v4/historical/sports", "/oddsapi/v3/sports", "/oddsapi/", "/sportsdb/anything.php", "/sportsdb/"):
    s4, _, _ = get(p); chk(f"relais: {p} n'est pas transmis (attendu 404)", s4 == 404, s4)
s5, h5, _ = get("/oddsapi/v4/sports"); chk("relais autorise: Cache-Control no-store sur /oddsapi/", "no-store" in h5.get("cache-control", ""), h5.get("cache-control"))
print(f"\n== POST-DEPLOIEMENT: {ok}/{ok+ko} ==")
sys.exit(0 if not ko else 1)
