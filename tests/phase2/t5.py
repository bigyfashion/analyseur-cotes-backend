# Tests phase 2 (serveur 26.4.0): recuperation, MFA, suspension/roles, limites persistantes, matrice des droits.
import json, time, base64, hmac, hashlib, struct, subprocess, urllib.request, urllib.error, os, re, signal, sys, threading
APP="/home/claude/analyseur-cotes-backend"
SECRET="local-test-secret-which-is-long-enough-0123456789abcdef"
ENVSH=". /tmp/audtests/env_p2.sh"
RES=[]; NOTES={}
def sh(cmd, **k): return subprocess.run(["bash","-c",cmd],capture_output=True,text=True,**k)
def psql(sql, db="p2"):
    return subprocess.run(["su","postgres","-c",f"psql -h /tmp -p 5544 -d {db} -tAc \"{sql}\""],capture_output=True,text=True)
PROCS={}
def start(port, extra="", name=None):
    name=name or str(port)
    log=open(f"/tmp/audtests/srv_{name}.log","w")
    p=subprocess.Popen(["bash","-c",f"{ENVSH}; export PORT={port}; {extra} exec node server.js"],cwd=APP,stdout=log,stderr=log,preexec_fn=os.setsid)
    PROCS[name]=p
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://localhost:{port}/api/v1/health",timeout=1); return p
        except Exception: time.sleep(0.25)
    raise RuntimeError("serveur non demarre "+name)
def stop(name):
    p=PROCS.pop(name,None)
    if p:
        try: os.killpg(os.getpgid(p.pid), signal.SIGTERM)
        except Exception: pass
        p.wait(timeout=10)
def call(method, path, body=None, token=None, headers=None, port=3070, raw=None):
    h={"Content-Type":"application/json"}
    if token: h["Authorization"]="Bearer "+token
    if headers: h.update(headers)
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req=urllib.request.Request(f"http://localhost:{port}/api/v1"+path, data=data, method=method, headers=h)
    t=time.time()
    try:
        r=urllib.request.urlopen(req, timeout=60); code=r.status; txt=r.read().decode(); hd=dict(r.headers)
    except urllib.error.HTTPError as e:
        code=e.code; txt=e.read().decode(); hd=dict(e.headers)
    try: j=json.loads(txt)
    except Exception: j=txt[:200]
    return code,j,hd,time.time()-t
def chk(name, ok, info=""):
    RES.append(bool(ok)); print(("PASS " if ok else "FAIL ")+name+(" | "+str(info)[:160] if info else ""))
_ip=[0]
def ip():
    _ip[0]+=1; return {"X-Forwarded-For":f"10.7.{_ip[0]//250}.{_ip[0]%250+1}"}
def b64(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def forge(payload, secret=SECRET):
    h=b64(json.dumps({"alg":"HS256","typ":"JWT"}).encode()); p=b64(json.dumps(payload).encode())
    s=b64(hmac.new(secret.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest()); return f"{h}.{p}.{s}"
B32="ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
def b32dec(s):
    bits=0;val=0;out=bytearray()
    for c in s.upper().rstrip("="):
        val=(val<<5)|B32.index(c);bits+=5
        if bits>=8: out.append((val>>(bits-8))&255);bits-=8
    return bytes(out)
def totp(secret, t=None, d=0):
    step=int((t or time.time())//30)+d
    h=hmac.new(b32dec(secret), struct.pack(">Q",step), hashlib.sha1).digest()
    o=h[-1]&15; n=struct.unpack(">I",h[o:o+4])[0]&0x7fffffff
    return str(n%10**6).zfill(6)
def fresh():
    psql("update users set mfa_dernier_pas=0 where email='admin@test.local'"); return totp(SEC)
def mails(): 
    try: return [json.loads(l) for l in open("/tmp/smtpsink/mails.jsonl")]
    except FileNotFoundError: return []
def attend_mail(to, sujet_contient, depuis, delai=8):
    t=time.time()
    while time.time()-t<delai:
        for m in mails()[depuis:]:
            if to in m["to"].lower() and sujet_contient in m["subject"]: return m
        time.sleep(0.2)
    return None
def uid(email): return int(psql(f"select id from users where email='{email}'").stdout.strip())

# --- Preparation: base neuve, serveur A (3070)
sh("rm -f /tmp/smtpsink/mails.jsonl")
subprocess.run(["su","postgres","-c","psql -h /tmp -p 5544 -c 'DROP DATABASE IF EXISTS p2' -c 'CREATE DATABASE p2'"],capture_output=True)
r=sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345' && node scripts/create-admin.js admin2@test.local 'AdminPass2-12345'",cwd=APP)
chk("creation des 2 admins par script", r.returncode==0, r.stdout.strip().splitlines()[-1:] )
start(3070,name="A")

c,j,hd,_=call("GET","/health"); chk("health: version 26.4.0 + courriel actif", j.get("version")=="26.4.0" and j.get("recuperationCourriel") is True, j)
chk("Cache-Control: no-store sur l'API", hd.get("Cache-Control")=="no-store", hd.get("Cache-Control"))
c,j,hd,_=call("GET","/subscriptions/plans"); chk("no-store aussi sur une route publique", hd.get("Cache-Control")=="no-store")

# ======================= Recuperation de compte =======================
PW="Victime-12345"
c,u,_,_=call("POST","/auth/register",{"email":"victime@test.local","password":PW},headers=ip()); chk("inscription 201", c==201)
UT,UR=u["accessToken"],u["refreshToken"]
n0=len(mails())
c1,j1,_,t1=call("POST","/auth/forgot-password",{"email":"victime@test.local"},headers=ip())
c2,j2,_,t2=call("POST","/auth/forgot-password",{"email":"inconnu@test.local"},headers=ip())
chk("forgot: meme statut et meme corps (compte existant / inconnu)", c1==200 and c2==200 and j1==j2, (c1,c2))
chk("forgot: temps de reponse comparable", abs(t1-t2)<0.15, f"{t1:.3f}s vs {t2:.3f}s")
m=attend_mail("victime@test.local","Réinitialisation",n0)
chk("courriel de recuperation recu (STARTTLS)", m is not None and m.get("tls") is True)
time.sleep(0.5)
chk("aucun courriel pour un compte inconnu", not any("inconnu@" in x["to"] for x in mails()))
tok=re.search(r"#recuperation=([A-Za-z0-9_-]+)",m["text"]).group(1) if m else ""
chk("jeton de 256 bits dans le fragment de l'URL", len(tok)>=43 and "#recuperation=" in m["text"], len(tok))
chk("seule l'empreinte du jeton est en base", psql(f"select count(*) from password_reset_tokens where token_hash='{tok}'").stdout.strip()=="0" and psql(f"select char_length(token_hash) from password_reset_tokens limit 1").stdout.strip()=="64")
# un second jeton invalide le premier
n1=len(mails()); call("POST","/auth/forgot-password",{"email":"victime@test.local"},headers=ip())
m2=attend_mail("victime@test.local","Réinitialisation",n1); tok2=re.search(r"#recuperation=([A-Za-z0-9_-]+)",m2["text"]).group(1)
c,j,_,_=call("POST","/auth/reset-password",{"token":tok,"newPassword":"Nouveau-12345!"},headers=ip()); chk("ancien jeton invalide apres une nouvelle demande", c==400, j)
c,j,_,_=call("POST","/auth/reset-password",{"token":"x"*40,"newPassword":"Nouveau-12345!"},headers=ip()); chk("jeton inventé refuse (400, message generique)", c==400)
c,j,_,_=call("POST","/auth/reset-password",{"token":tok2,"newPassword":"court"},headers=ip()); chk("mot de passe trop court refuse", c==400)
c,j,_,_=call("POST","/auth/reset-password",{"token":tok2,"newPassword":"é"*37},headers=ip()); chk("73 octets refuse a la reinitialisation (pas de troncature)", c==400)
# course: deux requetes simultanees avec le meme jeton
out=[]
def go(): out.append(call("POST","/auth/reset-password",{"token":tok2,"newPassword":"Nouveau-12345!"},headers=ip())[0])
th=[threading.Thread(target=go) for _ in range(4)]; [t.start() for t in th]; [t.join() for t in th]
chk("jeton a usage unique, meme en simultane (1 succes sur 4)", sorted(out)==[200,400,400,400], out)
mn=attend_mail("victime@test.local","a été modifié",n1); chk("notification de changement de mot de passe envoyee", mn is not None)
c,_,_,_=call("POST","/auth/login",{"email":"victime@test.local","password":PW},headers=ip()); chk("ancien mot de passe refuse", c==401)
c,j,_,_=call("POST","/auth/login",{"email":"victime@test.local","password":"Nouveau-12345!"},headers=ip()); chk("nouveau mot de passe accepte", c==200); PW="Nouveau-12345!"
c,_,_,_=call("GET","/subscriptions/me",token=UT); chk("ancien jeton d'acces coupe apres recuperation", c==401)
c,_,_,_=call("POST","/auth/refresh",{"refreshToken":UR},headers=ip()); chk("ancien jeton de renouvellement coupe", c==401)
# expiration
n2=len(mails()); call("POST","/auth/forgot-password",{"email":"victime@test.local"},headers=ip())
m3=attend_mail("victime@test.local","Réinitialisation",n2); tok3=re.search(r"#recuperation=([A-Za-z0-9_-]+)",m3["text"]).group(1)
psql("update password_reset_tokens set expires_at='2000-01-01 00:00:00' where used_at is null")
c,j,_,_=call("POST","/auth/reset-password",{"token":tok3,"newPassword":"Autre-12345!!"},headers=ip()); chk("jeton expire (30 min) refuse", c==400)
# limite par courriel
codes=[call("POST","/auth/forgot-password",{"email":"limite@test.local"},headers=ip())[0] for _ in range(5)]
chk("limite de demandes par courriel (3/heure) puis 429", codes[:3]==[200,200,200] and codes[3]==429, codes)

# ======================= Changement de mot de passe =======================
c,l,_,_=call("POST","/auth/login",{"email":"victime@test.local","password":PW},headers=ip()); T1,R1=l["accessToken"],l["refreshToken"]
c,l2,_,_=call("POST","/auth/login",{"email":"victime@test.local","password":PW},headers=ip()); T2=l2["accessToken"]
c,_,_,_=call("POST","/auth/change-password",{"currentPassword":"faux-mot-de-passe","newPassword":"Encore-12345!!"},token=T1); chk("change-password: mauvais mot de passe actuel -> 401", c==401)
n3=len(mails())
c,j,_,_=call("POST","/auth/change-password",{"currentPassword":PW,"newPassword":"Encore-12345!!"},token=T1); chk("change-password OK + nouveaux jetons", c==200 and "accessToken" in j, c)
PW="Encore-12345!!"
c,_,_,_=call("GET","/subscriptions/me",token=T2); chk("autre session coupee apres changement de mot de passe", c==401)
c,_,_,_=call("GET","/subscriptions/me",token=j["accessToken"]); chk("session courante conservee", c==200)
chk("notification de changement envoyee", attend_mail("victime@test.local","a été modifié",n3) is not None)

# ======================= Double authentification =======================
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip()); A0=l["accessToken"]
c,_,_,_=call("GET","/admin/users",token=A0); chk("admin sans MFA: acces admin (comportement par defaut conserve)", c==200)
c,s,_,_=call("POST","/auth/mfa/setup",token=A0); chk("mfa/setup renvoie secret + otpauth", c==200 and re.fullmatch(r"[A-Z2-7]{32}",s.get("secret","")) and s["otpauthUri"].startswith("otpauth://totp/"))
SEC=s["secret"]
chk("secret chiffre au repos (non lisible en base)", SEC not in psql("select mfa_secret_enc from users where email='admin@test.local'").stdout)
c,_,_,_=call("POST","/auth/mfa/activate",{"code":"000000"},token=A0,headers=ip()); chk("activation avec un faux code refusee", c==400)
c,act,_,_=call("POST","/auth/mfa/activate",{"code":totp(SEC)},token=A0,headers=ip()); chk("activation avec un bon code + 8 codes de secours + nouveaux jetons", c==200 and len(act.get("codesSecours",[]))==8 and "accessToken" in act, c)
RC=act["codesSecours"]; AMFA=act["accessToken"]
chk("codes de secours stockes hachés", not any(x.replace("-","") in psql("select string_agg(code_hash,',') from mfa_recovery_codes").stdout for x in RC))
c,_,_,_=call("GET","/subscriptions/me",token=A0); chk("anciennes sessions de l'admin coupees a l'activation", c==401)
c,_,_,_=call("GET","/admin/users",token=AMFA); chk("session MFA: acces admin", c==200)
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip())
chk("login admin MFA: aucun jeton de session, seulement mfaToken", c==200 and l.get("mfaRequired") is True and "accessToken" not in l and "refreshToken" not in l, list(l))
MT=l["mfaToken"]
c,_,_,_=call("GET","/admin/users",token=MT); chk("mfaToken inutilisable comme jeton d'acces", c==401)
c,_,_,_=call("POST","/auth/mfa/verify",{"mfaToken":AMFA,"code":totp(SEC)},headers=ip()); chk("jeton d'acces inutilisable comme mfaToken", c==401)
c,_,_,_=call("POST","/auth/mfa/verify",{"mfaToken":MT,"code":"123456"},headers=ip()); chk("mauvais code refuse", c==401)
code=fresh(); c,v,_,_=call("POST","/auth/mfa/verify",{"mfaToken":MT,"code":code},headers=ip()); chk("bon code -> jetons de session", c==200 and "accessToken" in v, c)
c,_,_,_=call("GET","/admin/users",token=v["accessToken"]); chk("session apres verify: acces admin", c==200)
# rejeu du meme code
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip()); MT2=l["mfaToken"]
c,_,_,_=call("POST","/auth/mfa/verify",{"mfaToken":MT2,"code":code},headers=ip()); chk("rejeu du meme code TOTP refuse", c==401)
# jeton sans mfa pour un compte MFA
uidA=uid("admin@test.local")
tv=int(psql("select token_version from users where email='admin@test.local'").stdout.strip())
nomfa=forge({"sub":uidA,"type":"access","tv":tv,"mfa":0,"exp":int(time.time())+600})
c,j,_,_=call("GET","/admin/users",token=nomfa); chk("jeton admin sans 2e facteur refuse sur /admin (403 mfa_requise)", c==403 and j.get("code")=="mfa_requise", j)
c,_,_,_=call("GET","/subscriptions/me",token=nomfa); chk("meme jeton: routes non admin toujours accessibles", c==200)
# renouvellement conserve le niveau MFA
c,rr,_,_=call("POST","/auth/refresh",{"refreshToken":v["refreshToken"]},headers=ip())
c2,_,_,_=call("GET","/admin/users",token=rr["accessToken"]); chk("le renouvellement conserve le niveau MFA", c==200 and c2==200)
# code de secours
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip())
c,v2,_,_=call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":RC[0]},headers=ip()); chk("code de secours accepte", c==200)
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip())
c,_,_,_=call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":RC[0]},headers=ip()); chk("code de secours a usage unique", c==401)
# un jeton falsifie ne doit pas bloquer le vrai compte
psql("delete from rate_limits")
fake=forge({"sub":uidA,"type":"mfa","tv":tv,"exp":int(time.time())+300},secret="autre-secret-0123456789abcdefghijklmnop")
fk=[call("POST","/auth/mfa/verify",{"mfaToken":fake,"code":"111111"},headers={"X-Forwarded-For":"10.99.0.1"})[0] for _ in range(7)]
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip())
c,vv,_,_=call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":fresh()},headers=ip())
chk("jetons falsifies comptes contre l'IP de l'attaquant, le vrai compte n'est pas bloque", 429 in fk and c==200, (fk,c))
psql("delete from rate_limits")
# force brute: 5 echecs/15 min par compte
l=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip())[1]
res=[call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":str(100000+i)},headers=ip())[0] for i in range(7)]
chk("force brute du 2e facteur: 429 apres 5 echecs (meme depuis des IP differentes)", res[:5]==[401]*5 and 429 in res[5:], res)
# recuperation de compte MFA: le courriel seul ne suffit pas
psql("delete from rate_limits")
n4=len(mails()); call("POST","/auth/forgot-password",{"email":"admin@test.local"},headers=ip())
m4=attend_mail("admin@test.local","Réinitialisation",n4); tk=re.search(r"#recuperation=([A-Za-z0-9_-]+)",m4["text"]).group(1)
c,j,_,_=call("POST","/auth/reset-password",{"token":tk,"newPassword":"AdminNouveau-123"},headers=ip()); chk("recuperation d'un compte MFA sans code -> 401 mfaRequired (jeton non consomme)", c==401 and j.get("mfaRequired") is True, j)
c,_,_,_=call("POST","/auth/reset-password",{"token":tk,"newPassword":"AdminNouveau-123","mfaCode":"000000"},headers=ip()); chk("avec un faux code -> refuse", c==401)
c,_,_,_=call("POST","/auth/reset-password",{"token":tk,"newPassword":"AdminNouveau-123","mfaCode":totp(SEC,d=0) if totp(SEC)!=code else RC[1]},headers=ip()); chk("avec un code valide -> mot de passe change", c==200, c)
ADMPW="AdminNouveau-123"
# desactivation
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":ADMPW},headers=ip()); 
psql("delete from rate_limits")
c,v,_,_=call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":RC[2]},headers=ip()); AM=v["accessToken"]
c,_,_,_=call("POST","/auth/mfa/disable",{"password":"mauvais","code":RC[3]},token=AM,headers=ip()); chk("desactivation: mot de passe faux refuse", c==401)
c,_,_,_=call("POST","/auth/mfa/disable",{"password":ADMPW,"code":"000000"},token=AM,headers=ip()); chk("desactivation: code faux refuse", c==401)
c,d,_,_=call("POST","/auth/mfa/disable",{"password":ADMPW,"code":RC[3]},token=AM,headers=ip()); chk("desactivation avec mot de passe + code", c==200)
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":ADMPW},headers=ip()); chk("apres desactivation: login direct", c==200 and "accessToken" in l)
ADM=l["accessToken"]
chk("notifications MFA envoyees", any("Double authentification" in m["subject"] for m in mails()))

# ======================= Suspension et roles =======================
c,uu,_,_=call("POST","/auth/register",{"email":"eleve@test.local","password":"Eleve-12345!"},headers=ip()); UTK,URF=uu["accessToken"],uu["refreshToken"]; UID=uu["user"]["id"]
c,_,_,_=call("GET","/coupons/today",token=UTK); chk("abonne actif: coupons du jour 200", c==200)
c,_,_,_=call("PUT",f"/admin/users/{UID}/status",{"statut":"suspendu"},token=UTK); chk("un abonne ne peut pas suspendre (403)", c==403)
c,_,_,_=call("PUT",f"/admin/users/{UID}/status",{"statut":"suspendu"},token=ADM); chk("admin suspend le compte", c==200)
c,j,_,_=call("GET","/coupons/today",token=UTK); chk("suspension immediate: jeton encore valide refuse (401 apres coupure)", c in (401,403), c)
c,j,_,_=call("POST","/auth/login",{"email":"eleve@test.local","password":"Eleve-12345!"},headers=ip()); chk("login d'un compte suspendu -> 403", c==403 and j.get("code")=="compte_suspendu")
c,j,_,_=call("POST","/auth/login",{"email":"eleve@test.local","password":"mauvais-mot-de-passe"},headers=ip()); chk("mauvais mot de passe -> 401 (la suspension ne fuit pas)", c==401)
c,_,_,_=call("POST","/auth/refresh",{"refreshToken":URF},headers=ip()); chk("renouvellement refuse pour un compte suspendu", c==401)
n5=len(mails()); call("POST","/auth/forgot-password",{"email":"eleve@test.local"},headers=ip()); time.sleep(1)
chk("pas de courriel de recuperation pour un compte suspendu", not any("eleve@" in m["to"] for m in mails()[n5:]))
c,_,_,_=call("PUT",f"/admin/users/{UID}/status",{"statut":"actif"},token=ADM); chk("admin reactive le compte", c==200)
c,uu,_,_=call("POST","/auth/login",{"email":"eleve@test.local","password":"Eleve-12345!"},headers=ip()); chk("login apres reactivation", c==200); UTK=uu["accessToken"]
# roles
c,_,_,_=call("PUT",f"/admin/users/{UID}/role",{"role":"administrateur"},token=ADM); chk("promotion en administrateur", c==200)
c,uu,_,_=call("POST","/auth/login",{"email":"eleve@test.local","password":"Eleve-12345!"},headers=ip()); PT=uu["accessToken"]
c,_,_,_=call("GET","/admin/users",token=PT); chk("nouveau role effectif tout de suite", c==200)
c,_,_,_=call("PUT",f"/admin/users/{UID}/role",{"role":"abonne"},token=ADM); chk("retrogradation", c==200)
c,_,_,_=call("GET","/admin/users",token=PT); chk("privileges retires immediatement avec le meme jeton", c in (401,403), c)
c,_,_,_=call("PUT",f"/admin/users/{uidA}/role",{"role":"abonne"},token=ADM); chk("on ne peut pas modifier son propre role", c==400)
a2=call("POST","/auth/login",{"email":"admin2@test.local","password":"AdminPass2-12345"},headers=ip())[1]["accessToken"]
c,_,_,_=call("PUT",f"/admin/users/{uid('admin2@test.local')}/role",{"role":"abonne"},token=ADM); chk("retrograder l'autre admin OK (il en reste un)", c==200)
c,_,_,_=call("PUT",f"/admin/users/{uidA}/status",{"statut":"suspendu"},token=a2); chk("un admin retrograde ne peut plus agir", c in (401,403))
c,j,_,_=call("PUT",f"/admin/users/{uid('admin2@test.local')}/role",{"role":"administrateur"},token=ADM); chk("re-promotion admin2", c==200)
c,_,_,_=call("PUT","/admin/users/abc/role",{"role":"abonne"},token=ADM); chk("id invalide -> 400", c==400)
c,_,_,_=call("PUT",f"/admin/users/{UID}/role",{"role":"root"},token=ADM); chk("role inconnu -> 400", c==400)
al=psql("select string_agg(action,',') from admin_audit_log").stdout
chk("changements traces dans le journal d'audit", "role_modifie" in al and "compte_suspendu" in al and "compte_reactive" in al, al)

# ======================= Tracabilite des coupons =======================
fut=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()+86400))
ADM=call("POST","/auth/login",{"email":"admin@test.local","password":ADMPW},headers=ip())[1]["accessToken"]
c,cp,_,_=call("POST","/coupons",{"palierCote":4,"coteCombinee":4.2,"probabiliteCombinee":0.24,"selections":[{"match":"A vs B","cote":2.05}],"premierCoupEnvoi":fut},token=ADM); chk("publication d'un coupon", c==201 and len(cp["coupon"].get("contenu_hash",""))==64, c)
CID=cp["coupon"]["id"]
r=psql(f"update coupons set cote_combinee=99 where id={CID}"); chk("UPDATE direct d'un coupon bloque par la base", "lecture seule" in (r.stderr+r.stdout), r.stderr.strip()[:90])
r=psql(f"delete from coupons where id={CID}"); chk("DELETE direct d'un coupon bloque par la base", "lecture seule" in (r.stderr+r.stdout))
c,_,_,_=call("POST","/coupons/result",{"couponId":CID,"gagne":True},token=ADM); chk("enregistrement du resultat", c==200)
r=psql(f"update coupon_results set gagne=0 where coupon_id={CID}"); chk("modification directe d'un resultat bloquee", "lecture seule" in (r.stderr+r.stdout))
c,_,_,_=call("POST","/coupons/result",{"couponId":CID,"gagne":False},token=ADM); chk("resultat non modifiable via l'API (409)", c==409)
al=psql("select string_agg(action,',') from admin_audit_log").stdout
chk("publication et resultat traces avec l'admin", "coupon_publie" in al and "coupon_resultat_enregistre" in al)
h=psql(f"select contenu_hash from coupons where id={CID}").stdout.strip()
sel=psql(f"select selections_json from coupons where id={CID}").stdout.strip()
pk=psql(f"select premier_coup_envoi from coupons where id={CID}").stdout.strip()
recalc=hashlib.sha256(json.dumps([4,4.2,0.24,sel,pk],separators=(",",":")).encode()).hexdigest()
chk("l'empreinte se recalcule a partir du contenu", recalc==h, (recalc[:10],h[:10]))

json.dump({"ok":sum(RES),"total":len(RES)},open("/tmp/audtests/t5_part1.json","w"))
print(f"\n== PARTIE 1: {sum(RES)}/{len(RES)} ==")
stop("A")
