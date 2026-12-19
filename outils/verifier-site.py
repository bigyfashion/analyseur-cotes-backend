#!/usr/bin/env python3
"""Controles de coherence du dossier du site (a lancer avant de deposer le dossier sur Netlify).
Usage: python3 verifier-site.py <dossier pwa> [--innerhtml]   Code de sortie 0 si tout est vert, 1 sinon."""
import re, sys, os, json
d = sys.argv[1].rstrip("/"); detail = "--innerhtml" in sys.argv
ok = []; ko = []
def chk(nom, cond, info=""):
    (ok if cond else ko).append((nom, info)); print(("PASS " if cond else "FAIL ") + nom + ((" | " + str(info)[:200]) if (info and not cond) else ""))
rd = lambda f: open(os.path.join(d, f), encoding="utf-8").read()
# ---- _headers et netlify.toml
hd = rd("_headers"); toml = rd("netlify.toml")
h = {}; 
for l in hd.splitlines():
    m = re.match(r"^\s{2}([A-Za-z-]+): (.+)$", l)
    if m and m.group(1) not in h and not l.startswith("  Cache-Control"): h[m.group(1)] = m.group(2).strip()
t = dict(re.findall(r'^\s{4}([A-Za-z-]+) = "(.+)"$', toml, re.M))
chk("_headers: les 8 en-tetes de securite sont presents", all(k in h for k in ["Content-Security-Policy","X-Content-Type-Options","X-Frame-Options","Referrer-Policy","Permissions-Policy","Strict-Transport-Security","Cross-Origin-Opener-Policy","Cross-Origin-Resource-Policy"]), list(h))
diff = [k for k in h if k in t and h[k] != t[k]]; manque = [k for k in h if k not in t]
chk("netlify.toml: memes en-tetes que _headers, memes valeurs", not diff and not manque, (diff, manque))
csp = h.get("Content-Security-Policy", ""); dirs = {x.split()[0]: x.split()[1:] for x in csp.split(";") if x.strip()}
chk("CSP: scripts uniquement du site (pas de 'unsafe-inline' ni 'unsafe-eval' ni hote externe)", dirs.get("script-src") == ["'self'"] and dirs.get("script-src-attr") == ["'none'"], dirs.get("script-src"))
chk("CSP: appels reseau limites au site et a *.onrender.com", dirs.get("connect-src") == ["'self'", "https://*.onrender.com"], dirs.get("connect-src"))
chk("CSP: frame-ancestors none, base-uri none, object-src none, form-action self", dirs.get("frame-ancestors") == ["'none'"] and dirs.get("base-uri") == ["'none'"] and dirs.get("object-src") == ["'none'"] and dirs.get("form-action") == ["'self'"])
chk("_headers: sw.js et pages en Cache-Control no-cache", all(re.search(re.escape(p) + r"\n\s+Cache-Control: no-cache", hd) for p in ["/sw.js", "/index.html", "/app.js", "/app2.js"]))
chk("_headers: relais /oddsapi/ et /sportsdb/ en no-store", all(re.search(re.escape(p) + r"\n\s+Cache-Control: no-store", hd) for p in ["/oddsapi/*", "/sportsdb/*"]))
# ---- redirections
rr = {}
for l in rd("_redirects").splitlines():
    if l.strip() and not l.startswith("#"):
        p = l.split(); rr[p[0]] = (p[1], p[2])
tr = {}
for blk in re.findall(r"\[\[redirects\]\](.*?)(?=\[\[|\Z)", toml, re.S):
    f = re.search(r'from = "(.+)"', blk).group(1); to = re.search(r'to = "(.+)"', blk).group(1); st = re.search(r"status = (\d+)", blk).group(1); fo = "force = true" in blk
    tr[f] = (to, st + ("!" if fo else ""))
chk("_redirects et netlify.toml: memes redirections (liste blanche identique)", rr == tr, (set(rr) ^ set(tr)) or [k for k in rr if rr[k] != tr.get(k)])
chk("redirections: seulement des chemins precis (aucun relais ouvert /oddsapi/* ou /sportsdb/*)", all(k not in ("/oddsapi/*", "/sportsdb/*", "/*") for k in rr))
chk("redirections: destinations en https vers les deux fournisseurs prevus", all(re.match(r"https://(api\.the-odds-api\.com|www\.thesportsdb\.com)/", v[0]) for v in rr.values()))
# ---- pages et scripts
idx = rd("index.html")
chk("index.html: aucun script integre et aucun attribut on*", not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", idx) and not re.search(r"\son[a-z]+\s*=", idx, re.I))
srcs = re.findall(r'<script[^>]+src="([^"]+)"', idx)
chk("index.html: tous les scripts references existent dans le dossier", srcs and all(os.path.exists(os.path.join(d, s)) for s in srcs), srcs)
chk("index.html: aucune ressource externe chargee par la page (script, image, feuille de style, cadre); les liens <a> sont permis avec rel=noopener", not re.search(r'<(script|img|link|iframe|source|video|audio)\b[^>]*\b(src|href)="https?://', idx) and all("noopener" in a for a in re.findall(r'<a\b[^>]*target="_blank"[^>]*>', idx)))
ver = re.search(r'<small id="ver">(v[\d.]+)</small>', idx).group(1)
sw = rd("sw.js"); cache = re.search(r'const CACHE = "([^"]+)"', sw).group(1)
chk(f"version {ver}: nom du cache du Service Worker en accord", cache == "cotes20-" + ver.replace(".", "-").replace("v", "v"), (ver, cache))
assets = re.findall(r'"(\./[^"]+)"', re.search(r"const ASSETS = \[(.*?)\]", sw, re.S).group(1))
chk("sw.js: tous les fichiers pre-mis en cache existent", all(a == "./" or os.path.exists(os.path.join(d, a[2:])) for a in assets), assets)
chk("sw.js: jamais de cache pour les relais ni l'API des comptes, ni les requetes non GET", "oddsapi|sportsdb" in sw and 'req.method !== "GET"' in sw and "url.origin !== self.location.origin" in sw)
chk("LISEZ-MOI: meme numero de version", ver in rd("LISEZ-MOI.txt"))
mf = json.loads(rd("manifest.json")); chk("manifest: icones presentes", all(os.path.exists(os.path.join(d, i["src"])) for i in mf.get("icons", [])))
chk("aucun secret ni cle dans les fichiers du site", not any(re.search(r"(apikey|api_key|secret|password)\s*[:=]\s*[\"'][A-Za-z0-9_\-]{16,}[\"']", rd(f), re.I) for f in ["index.html", "app.js", "app2.js", "sw.js"]))
# ---- analyse statique des innerHTML
SURES = re.compile(r"^(esc\(|\+|Number\(|Math\.|fmt|.*\.toFixed\(|.*\.length\b|\d|\"|'|`)")
def interpolations(src):
    res = []
    for m in re.finditer(r"\.innerHTML\s*\+?=\s*(`(?:\\.|[^`\\])*`|[^;]+;)", src):
        corps = m.group(1); ligne = src.count("\n", 0, m.start()) + 1
        for e in re.findall(r"\$\{((?:[^{}]|\{[^{}]*\})*)\}", corps):
            res.append((ligne, e.strip()))
    return res
# Expressions classees sures apres lecture du code (valeurs numeriques calculees localement, constantes ou texte deja echappe).
CLASSEES = [
 (r"^next\?`Prochains coups d'envoi: \$\{next\}\.`:\"\"$", "liste de coups d'envoi: noms deja passes par esc(), dates formatees localement"),
 (r"^(estimate|rem|minOdds|maxOdds\?.*|nSel|nProb|t|ruined/N>0\.2\?.*|median>=s\.bk\?.*|\+h\.n|\+a\.n)$", "nombres calcules localement (num() / parseFloat) ou constantes de couleur"),
 (r"^(pct|money)\(.*\)$", "formateurs numeriques"),
 (r"^formeMsg$", "chaine construite avec esc() sur chaque nom d'equipe"),
 (r"^SESSION\.user\.(role|mfa_active)[=?].*$", "choix entre deux libelles constants"),
 (r"^s\??\??.*(\"pos\"|\"Actif|fmtDate).*$", "libelles constants ou date formatee"),
 (r"^codes$", "codes de secours deja echappes par esc() puis joints"),
 (r"^h\.slice\(0,\d+\)\.map\(c=>couponCard\(c\)\)\.join\(\"\"\)$", "couponCard() echappe chaque champ (esc() ou nombre)"),
 (r"^s\.(total|roiParDollarMise>=0\?.*)$", "nombre calcule par le serveur / libelle constant"),
 (r"^(pr\?.*|!pr)$", "booleen: libelles constants"),
]
sans = []
for f in ["app.js", "app2.js"]:
    for ligne, e in interpolations(rd(f)):
        if not (SURES.match(e) or e.startswith("esc(") or re.fullmatch(r"[+\-]?[A-Za-z_.]+\.toFixed\(\d\)", e) or any(re.match(p, e) for p, _ in CLASSEES)):
            sans.append((f, ligne, e[:90]))
if detail:
    print("--- interpolations innerHTML sans esc() ni conversion numerique evidente (a classer): %d" % len(sans))
    for f, l, e in sans: print(f"   {f}:{l}  ${{{e}}}")
chk("innerHTML: aucune interpolation non protegee et non classee (voir --innerhtml)", not sans, sans[:5])
print(f"\n== SITE: {len(ok)}/{len(ok)+len(ko)} ==  (interpolations innerHTML non protegees a classer: {len(sans)})")
sys.exit(0 if not ko else 1)
