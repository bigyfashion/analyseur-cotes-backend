import json, time, base64, hmac, hashlib, subprocess, urllib.request, urllib.error
B="http://localhost:3057/api/v1"
SECRET="local-test-secret-which-is-long-enough-0123456789abcdef"
RES=[]
def call(method, path, body=None, token=None, headers=None, raw=None):
    h={"Content-Type":"application/json"}
    if token: h["Authorization"]="Bearer "+token
    if headers: h.update(headers)
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req=urllib.request.Request(B+path, data=data, method=method, headers=h)
    t=time.time()
    try:
        r=urllib.request.urlopen(req, timeout=60); code=r.status; txt=r.read().decode(); hd=dict(r.headers)
    except urllib.error.HTTPError as e:
        code=e.code; txt=e.read().decode(); hd=dict(e.headers)
    try: j=json.loads(txt)
    except: j=txt[:120]
    return code,j,hd,time.time()-t
def chk(name, ok, info=""):
    RES.append(ok); print(("PASS " if ok else "FAIL ")+name+(" | "+str(info) if info else ""))
def b64(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def psql(sql):
    return subprocess.run(["su","postgres","-c",f"psql -h /tmp -p 5544 -d audit2 -tAc \"{sql}\""],capture_output=True,text=True).stdout.strip()
ip=lambda n:{"X-Forwarded-For":f"10.1.{n//250}.{n%250+1}"}

c,j,_,_=call("GET","/health"); chk("health 26.4.0", j.get("version")=="26.4.0", j)
c,adm,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(1)); chk("admin login", c==200, c); AT=adm["accessToken"]; AR=adm["refreshToken"]
c,u,_,_=call("POST","/auth/register",{"email":"Victime@Test.local","password":"Victime-12345"},headers=ip(2)); chk("register 201", c==201, c)
UT,UR=u["accessToken"],u["refreshToken"]
chk("email en minuscules", u["user"]["email"]=="victime@test.local")
chk("pas de token_version/hash exposés", "token_version" not in u["user"] and "password_hash" not in u["user"])

# --- validation
for name,body,raw in [("email invalide",{"email":"pas-un-email","password":"1234567890"},None),
    ("email avec balises",{"email":"<script>alert(1)</script>@x.y","password":"1234567890"},None),
    ("mot de passe 5000 car.",{"email":"long@x.y","password":"a"*5000},None),
    ("mot de passe 73 octets",{"email":"b73@x.y","password":"é"*37},None),
    ("email nombre",{"email":123,"password":"1234567890"},None),
    ("mot de passe tableau",{"email":"t@x.y","password":["a"]},None),
    ("rôle injecté ignoré",None,None)]:
    if body is None: continue
    c,j,_,_=call("POST","/auth/register",body,headers=ip(3)); chk("register refuse: "+name, c==400, (c,j.get("error") if isinstance(j,dict) else j))
c,j,_,_=call("POST","/auth/register",raw=b'{"email":',headers=ip(3)); chk("JSON invalide -> 400", c==400, (c,j))
c,j,_,_=call("POST","/auth/register",raw=b'{"email":"a@b.cd","password":"'+b"x"*200000+b'"}',headers=ip(3)); chk("corps 200 Ko -> 413", c==413, (c,j))
c,j,_,_=call("POST","/auth/register",{"email":"pirate@exemple.com","password":"1234567890","role":"administrateur"},headers=ip(3)); chk("role=administrateur ignoré", c==201 and j["user"]["role"]=="abonne")
c,j,_,_=call("POST","/auth/login",{"email":"' OR '1'='1' --","password":"x"},headers=ip(4)); chk("injection SQL login -> 401", c==401, c)
c,j,_,_=call("POST","/auth/login",{"email":{"$ne":""},"password":"x"},headers=ip(4)); chk("login email objet -> 400", c==400, c)
c,j,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":["a"]},headers=ip(4)); chk("login mdp tableau -> 400", c==400, c)
c,j,hd,_=call("POST","/auth/register",{"email":"gzip@x.y","password":"1234567890"},headers={"Content-Encoding":"gzip",**ip(5)}); chk("corps compressé refusé (415)", c==415, c)

# --- timing
te=[call("POST","/auth/login",{"email":"victime@test.local","password":"mauvais-mdp"},headers=ip(10+i))[3] for i in range(3)]
ts=[call("POST","/auth/login",{"email":f"inconnu{i}@x.y","password":"mauvais-mdp"},headers=ip(20+i))[3] for i in range(3)]
chk("temps de réponse égalisé (inconnu vs connu)", abs(sum(te)/3-sum(ts)/3)<0.12, (round(sum(ts)/3,3),round(sum(te)/3,3)))

# --- jetons
c,_,_,_=call("GET","/subscriptions/me",token=UT); chk("access token ok", c==200)
c,_,_,_=call("GET","/subscriptions/me",token=UR); chk("refresh token refusé comme access token", c==401, c)
c,_,_,_=call("POST","/auth/refresh",{"refreshToken":UT}); chk("access token refusé comme refresh", c==401, c)
hdr=b64(json.dumps({"alg":"none","typ":"JWT"}).encode()); pl=b64(json.dumps({"sub":1,"type":"access","tv":0,"exp":int(time.time())+999}).encode())
c,_,_,_=call("GET","/admin/settings",token=f"{hdr}.{pl}."); chk("JWT alg=none refusé", c==401)
h2=b64(json.dumps({"alg":"HS256","typ":"JWT"}).encode()); sig=b64(hmac.new(b"autre-secret",f"{h2}.{pl}".encode(),hashlib.sha256).digest())
c,_,_,_=call("GET","/admin/settings",token=f"{h2}.{pl}.{sig}"); chk("JWT mauvaise signature refusé", c==401)
# rotation
c,r1,_,_=call("POST","/auth/refresh",{"refreshToken":UR},headers=ip(30)); chk("refresh 1 ok + nouveaux jetons", c==200 and "refreshToken" in r1 and r1["refreshToken"]!=UR, c)
c,_,_,_=call("POST","/auth/refresh",{"refreshToken":UR},headers=ip(30)); chk("réutilisation dans le délai de grâce: refusée sans tout couper", c==401, c)
c,r2,_,_=call("POST","/auth/refresh",{"refreshToken":r1["refreshToken"]},headers=ip(30)); chk("le nouveau refresh marche encore (pas de coupure en grâce)", c==200, c)
time.sleep(21)
c,_,_,_=call("POST","/auth/refresh",{"refreshToken":r1["refreshToken"]},headers=ip(30)); chk("réutilisation hors grâce: refusée", c==401, c)
c,_,_,_=call("POST","/auth/refresh",{"refreshToken":r2["refreshToken"]},headers=ip(30)); chk("... et toutes les sessions du compte sont coupées", c==401, c)
c,_,_,_=call("GET","/subscriptions/me",token=r2["accessToken"]); chk("... access token aussi coupé", c==401, c)
# logout
c,l,_,_=call("POST","/auth/login",{"email":"victime@test.local","password":"Victime-12345"},headers=ip(31)); chk("reconnexion ok", c==200)
c,_,_,_=call("POST","/auth/logout",token=l["accessToken"]); chk("logout 200", c==200)
c,_,_,_=call("GET","/subscriptions/me",token=l["accessToken"]); chk("après logout: access token refusé", c==401)
c,_,_,_=call("POST","/auth/refresh",{"refreshToken":l["refreshToken"]},headers=ip(31)); chk("après logout: refresh refusé", c==401)
# reset par jeton
c,l,_,_=call("POST","/auth/login",{"email":"victime@test.local","password":"Victime-12345"},headers=ip(32))
SETUP="setup-token-local-de-test-assez-long-0123456789"
c,_,_,_=call("POST","/setup/reset-password",{"email":"victime@test.local","newPassword":"NouveauMdp-12345"},headers={"x-setup-token":SETUP,**ip(33)}); chk("reset avec bon jeton", c==200, c)
c,_,_,_=call("GET","/subscriptions/me",token=l["accessToken"]); chk("après reset: ancien access token coupé", c==401, c)
c,_,_,_=call("POST","/auth/refresh",{"refreshToken":l["refreshToken"]},headers=ip(32)); chk("après reset: ancien refresh coupé", c==401, c)
c,_,_,_=call("POST","/auth/login",{"email":"victime@test.local","password":"NouveauMdp-12345"},headers=ip(34)); chk("nouveau mot de passe fonctionne", c==200)
c,_,_,_=call("POST","/setup/reset-password",{"email":"victime@test.local","newPassword":"x"*12},headers={"x-setup-token":"mauvais",**ip(35)}); chk("mauvais jeton refusé", c==403)
c,_,_,_=call("POST","/setup/reset-password",{"email":"victime@test.local","newPassword":"court"},headers={"x-setup-token":SETUP,**ip(35)}); chk("reset: mot de passe trop court -> 400", c==400)

# --- admin
c,adm,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(40)); AT=adm["accessToken"]
c,u2,_,_=call("POST","/auth/login",{"email":"victime@test.local","password":"NouveauMdp-12345"},headers=ip(41)); UT=u2["accessToken"]
for p in ["/admin/settings","/admin/subscribers","/admin/audit-log","/admin/security-log","/admin/plans","/admin/payment-methods"]:
    c1,_,_,_=call("GET",p,token=UT); c2,_,_,_=call("GET",p); c3,_,_,_=call("GET",p,token=AT)
    chk(f"GET {p}: abonné 403, anonyme 401, admin 200", (c1,c2,c3)==(403,401,200), (c1,c2,c3))
c,j,_,_=call("PUT","/admin/plans",{"periodicite":"mensuelle","prixCents":"abc"},token=AT); chk("PUT /admin/plans prix invalide -> 400", c==400, c)
c,j,_,_=call("PUT","/admin/settings",{"paiementRequis":"oui"},token=AT); chk("PUT /admin/settings non booléen -> 400", c==400, c)
kick=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time()+7200))
c,j,_,_=call("POST","/coupons",{"palierCote":5,"coteCombinee":5.2,"probabiliteCombinee":0.18,"selections":[{"match":"SECRET A vs B","selection":"PREMIUM","cote":2.1}],"premierCoupEnvoi":"pas une date"},token=AT); chk("coupon date invalide -> 400", c==400, c)
c,j,_,_=call("POST","/coupons",{"palierCote":5,"coteCombinee":5.2,"probabiliteCombinee":0.18,"selections":[{"match":"SECRET A vs B","selection":"PREMIUM","cote":2.1}],"premierCoupEnvoi":kick},token=AT); chk("coupon valide publié 201", c==201, c); CID=j["coupon"]["id"]
# paywall
c,j,_,_=call("GET","/coupons/performance"); chk("performance publique: détail masqué si non réglé", c==200 and "SECRET A vs B" not in json.dumps(j), c)
c,j,_,_=call("GET","/coupons/today",token=UT); chk("abonné voit le coupon du jour", c==200 and "SECRET A vs B" in json.dumps(j), c)
c,_,_,_=call("POST","/coupons/result",{"couponId":CID,"gagne":True},token=AT); chk("résultat enregistré", c==200)
c,j,_,_=call("GET","/coupons/performance"); chk("après règlement: détail visible", "SECRET A vs B" in json.dumps(j))
# rôle relu en base
psql("UPDATE users SET role='abonne' WHERE email='admin@test.local'")
c,_,_,_=call("GET","/admin/settings",token=AT); chk("admin rétrogradé perd l'accès immédiatement", c==403, c)
psql("UPDATE users SET role='administrateur' WHERE email='admin@test.local'")
c,_,_,_=call("GET","/admin/settings",token=AT); chk("promu de nouveau: accès rendu", c==200, c)

# --- limites
codes=[call("POST","/auth/login",{"email":"cible@x.y","password":"mauvais"},headers=ip(100+i))[0] for i in range(21)]
chk("20 échecs depuis 20 IP différentes puis blocage par compte (429)", codes[:20]==[401]*20 and codes[20]==429, codes[18:])
codes=[call("POST","/auth/login",{"email":"autre@x.y","password":"x"},headers=ip(900))[0] for _ in range(12)]
chk("limite par IP: 10 puis 429", codes[:10]==[401]*10 and codes[10]==429, codes[9:])
codes=[call("POST","/auth/register",{"email":f"flood{i}@exemple.com","password":"1234567890"},headers=ip(950))[0] for i in range(12)]
chk("inscription limitée: 10 par heure par IP", codes[:10]==[201]*10 and 429 in codes[10:], codes[9:])
# --- CORS
def cors(origin):
    r=urllib.request.Request(B+"/health",headers={"Origin":origin}); return urllib.request.urlopen(r).headers.get("Access-Control-Allow-Origin")
chk("CORS: site pirate refusé", cors("https://site-pirate.example") is None)
chk("CORS: site autorisé accepté", cors("https://analyseur-cotes-de-paris.netlify.app")=="https://analyseur-cotes-de-paris.netlify.app")
# --- webhooks
c,_,_,_=call("POST","/payments/paypal/webhook",{"subscriptionId":1,"statut":"confirme"},headers={"paypal-transmission-sig":"abc"}); chk("webhook paypal: toujours refusé", c==401)
body=json.dumps({"subscriptionId":1,"statut":"confirme"}).encode(); sg=hmac.new(b"secret-orange-test",body,hashlib.sha256).hexdigest()
c,j,_,_=call("POST","/payments/orange_money/webhook",raw=body,headers={"x-orange-money-signature":sg}); chk("webhook signé sans transaction initiée -> 404 (aucune activation)", c==404, (c,j))
c,j,_,_=call("POST","/payments/orange_money/webhook",raw=b'{"subscriptionId":1,"statut":"confirme"}'); chk("webhook non signé -> 401", c==401)
# --- journal
c,j,_,_=call("GET","/admin/security-log",token=AT); ev={x["event"] for x in j["journal"]}
chk("journal: échecs, réinitialisation, réutilisation de jeton, déconnexion, 429", {"login_echec","setup_reinitialisation_ok","setup_jeton_invalide","jeton_renouvellement_reutilise","deconnexion","trop_de_requetes"}<=ev, sorted(ev))
chk("journal sans mot de passe ni jeton", "NouveauMdp" not in json.dumps(j) and "Victime-12345" not in json.dumps(j))
print(f"\n{sum(RES)}/{len(RES)} PASS")
