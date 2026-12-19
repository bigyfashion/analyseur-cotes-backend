# Tests phase 2, partie 2: limites persistantes/multi-instances, MFA obligatoire, matrice des droits, journaux, concurrence, roles Postgres.
exec(open('/tmp/audtests/t5.py').read().split("# --- Preparation")[0])
import glob
sh("pkill -f 'node server.js'"); time.sleep(1)
sh("rm -f /tmp/smtpsink/mails.jsonl")
subprocess.run(["su","postgres","-c","psql -h /tmp -p 5544 -c 'DROP DATABASE IF EXISTS p2' -c 'CREATE DATABASE p2'"],capture_output=True)
r=sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345' && node scripts/create-admin.js admin2@test.local 'AdminPass2-12345'",cwd=APP)
start(3070,name="A")
start(3071,extra="export ADMIN_MFA_REQUIRED=true;",name="B")

# ===== Limites persistantes et partagees entre instances =====
X={"X-Forwarded-For":"10.55.0.9"}
bad=lambda port: call("POST","/auth/login",{"email":"personne@test.local","password":"mauvais-mot-de-passe"},headers=X,port=port)[0]
r=[bad(3070) for _ in range(5)]+[bad(3071) for _ in range(5)]
r11=bad(3070); r12=bad(3071)
chk("limite de connexion partagee entre 2 instances (5+5 echecs puis 429 des deux cotes)", r==[401]*10 and r11==429 and r12==429, (r11,r12))
stop("A"); start(3070,name="A")
chk("limite conservee apres redemarrage du serveur", bad(3070)==429)
psql("update rate_limits set reset_at = now() - interval '2 minutes'")
chk("la limite expire d'elle-meme a la fin de la fenetre", bad(3070)==401)

# ===== ADMIN_MFA_REQUIRED =====
c,l,_,_=call("POST","/auth/login",{"email":"admin2@test.local","password":"AdminPass2-12345"},headers=ip(),port=3071); T=l["accessToken"]
c,j,_,_=call("GET","/admin/users",token=T,port=3071); chk("ADMIN_MFA_REQUIRED: admin sans 2e facteur bloque (403 mfa_a_configurer)", c==403 and j.get("code")=="mfa_a_configurer", j)
c,j,_,_=call("GET","/admin/users",token=T,port=3070); chk("meme jeton sur l'instance sans l'exigence: acces (defaut conserve)", c==200)
c,s,_,_=call("POST","/auth/mfa/setup",token=T,port=3071); SEC2=s["secret"]
c,act,_,_=call("POST","/auth/mfa/activate",{"code":totp(SEC2)},token=T,headers=ip(),port=3071); chk("il peut quand meme configurer son 2e facteur", c==200)
c,_,_,_=call("GET","/admin/users",token=act["accessToken"],port=3071); chk("apres configuration: acces admin retabli", c==200)
RC2=act["codesSecours"]

# ===== Matrice des droits =====
def mk(email,pw="Matrice-12345!"):
    c,u,_,_=call("POST","/auth/register",{"email":email,"password":pw},headers=ip()); return u
act_u=mk("actif@test.local"); exp_u=mk("expire@test.local"); sus_u=mk("suspendu@test.local")
psql(f"update subscriptions set statut='expire', expire_le='2020-01-01 00:00:00' where user_id={exp_u['user']['id']}")
adm=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip())[1]
ADM=adm["accessToken"]
# admin2 (MFA actif): session avec 2e facteur et session forgee sans 2e facteur
c,l,_,_=call("POST","/auth/login",{"email":"admin2@test.local","password":"AdminPass2-12345"},headers=ip()); 
psql("update users set mfa_dernier_pas=0 where email='admin2@test.local'")
ADM_MFA=call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":totp(SEC2)},headers=ip())[1]["accessToken"]
id2=uid("admin2@test.local"); tv2=int(psql("select token_version from users where email='admin2@test.local'").stdout.strip())
ADM_SANS=forge({"sub":id2,"type":"access","tv":tv2,"mfa":0,"exp":int(time.time())+600})
call("PUT",f"/admin/users/{sus_u['user']['id']}/status",{"statut":"suspendu"},token=ADM)
tvs=int(psql(f"select token_version from users where id={sus_u['user']['id']}").stdout.strip())
SUS=forge({"sub":sus_u["user"]["id"],"type":"access","tv":tvs,"mfa":0,"exp":int(time.time())+600})
ROLES=[("visiteur",None),("abonne_actif",act_u["accessToken"]),("abonne_expire",exp_u["accessToken"]),("suspendu",SUS),("admin",ADM),("admin_2e_facteur",ADM_MFA),("admin_sans_2e_facteur",ADM_SANS)]
fut=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()+86400))
call("POST","/coupons",{"palierCote":5,"coteCombinee":5.5,"probabiliteCombinee":0.2,"selections":[{"match":"SECRET-MATCH-XYZ vs Autre","cote":2.3}],"premierCoupEnvoi":fut},token=ADM)
ROUTES=[("GET","/subscriptions/plans",None),("GET","/subscriptions/me",None),("POST","/subscriptions/subscribe",{}),("GET","/coupons/today",None),("GET","/coupons/performance",None),
 ("POST","/coupons",{}),("POST","/coupons/result",{}),("GET","/admin/plans",None),("GET","/admin/payment-methods",None),("GET","/admin/subscribers",None),
 ("GET","/admin/audit-log",None),("GET","/admin/security-log",None),("GET","/admin/settings",None),("PUT","/admin/settings",{}),("GET","/admin/users",None),
 ("PUT","/admin/users/1/role",{}),("PUT","/admin/users/1/status",{}),("POST","/auth/logout",None),("POST","/payments/paypal/webhook",{})]
MAT={}
for m,p,b in ROUTES:
    MAT[f"{m} {p}"]={}
    for rn,tk in ROLES:
        if p=="/auth/logout" and tk: MAT[f"{m} {p}"][rn]="(non teste: coupe la session)"; continue
        c,j,_,_=call(m,p,b if b is not None else None,token=tk,headers=ip())
        MAT[f"{m} {p}"][rn]=c
json.dump(MAT,open("/tmp/audtests/matrice.json","w"),ensure_ascii=False,indent=1)
g=lambda r,role: MAT[r][role]
public=["GET /subscriptions/plans","GET /coupons/performance"]
chk("routes publiques: 200 pour tous les profils (sauf suspendu non applicable)", all(g(r,x)==200 for r in public for x,_ in ROLES if x!="suspendu") )
admin_routes=[r for r in MAT if " /admin/" in r or r in ("POST /coupons","POST /coupons/result")]
chk("routes admin: refusees au visiteur (401)", all(g(r,"visiteur")==401 for r in admin_routes))
chk("routes admin: refusees a l'abonne actif, a l'abonne expire (403)", all(g(r,"abonne_actif")==403 and g(r,"abonne_expire")==403 for r in admin_routes))
chk("routes admin: refusees au compte suspendu (403)", all(g(r,"suspendu")==403 for r in admin_routes))
chk("routes admin: refusees a un admin dont la session n'a pas passe le 2e facteur (403)", all(g(r,"admin_sans_2e_facteur")==403 for r in admin_routes))
chk("routes admin: acceptees (200/400 validation) a l'admin et a l'admin 2e facteur", all(g(r,"admin") in (200,400,404) and g(r,"admin_2e_facteur") in (200,400,404) for r in admin_routes), {r:(g(r,'admin'),g(r,'admin_2e_facteur')) for r in admin_routes if g(r,'admin') not in (200,400,404)})
chk("coupons du jour: visiteur 401, actif 200, expire 402, suspendu 403", (g("GET /coupons/today","visiteur"),g("GET /coupons/today","abonne_actif"),g("GET /coupons/today","abonne_expire"),g("GET /coupons/today","suspendu"))==(401,200,402,403), [g("GET /coupons/today",x) for x,_ in ROLES])
chk("webhook paiement sans signature refuse (4xx)", 400<=g("POST /payments/paypal/webhook","visiteur")<500, g("POST /payments/paypal/webhook","visiteur"))
# donnees premium absentes des reponses non autorisees
def corps(tk): return json.dumps(call("GET","/coupons/performance",token=tk,headers=ip())[1])
chk("detail du coupon en attente absent de /coupons/performance (visiteur, expire, actif)", all("SECRET-MATCH-XYZ" not in corps(t) for t in (None,exp_u["accessToken"],act_u["accessToken"])))
chk("detail absent des reponses 401/402/403 de /coupons/today", all("SECRET-MATCH-XYZ" not in json.dumps(call("GET","/coupons/today",token=t,headers=ip())[1]) for t in (None,exp_u["accessToken"],SUS)))
chk("detail present pour l'abonne actif", "SECRET-MATCH-XYZ" in json.dumps(call("GET","/coupons/today",token=act_u["accessToken"],headers=ip())[1]))
# isolation des donnees
c,j,_,_=call("GET",f"/subscriptions/me?userId={exp_u['user']['id']}&user_id=1",token=act_u["accessToken"],headers=ip())
chk("isolation: /subscriptions/me ignore un identifiant fourni et renvoie le compte de l'appelant", c==200 and j.get("subscription",j).get("user_id",act_u["user"]["id"])==act_u["user"]["id"], j)
c,j,_,_=call("GET","/admin/subscribers",token=ADM,headers=ip()); chk("seul l'admin voit la liste des abonnes", c==200)
c,j,_,_=call("GET","/admin/users",token=ADM,headers=ip()); chk("liste des comptes: aucun hachage ni secret expose", c==200 and "password_hash" not in json.dumps(j) and "mfa_secret" not in json.dumps(j))

# ===== Confidentialite des reponses =====
c1,j1,_,_=call("POST","/auth/login",{"email":"actif@test.local","password":"mauvais-mot-de-passe"},headers=ip())
c2,j2,_,_=call("POST","/auth/login",{"email":"nexistepas@test.local","password":"mauvais-mot-de-passe"},headers=ip())
chk("login: meme reponse pour un compte existant et inconnu", (c1,j1)==(c2,j2), (j1,j2))
c,j,_,_=call("POST","/auth/register",{"email":"actif@test.local","password":"Matrice-12345!"},headers=ip()); chk("inscription d'un courriel existant: 409 (risque accepte, documente)", c==409)
# 72 octets
ok72="a"*72
c,_,_,_=call("POST","/auth/register",{"email":"b72@test.local","password":ok72},headers=ip()); chk("mot de passe de 72 octets exactement accepte", c==201)
c,_,_,_=call("POST","/auth/login",{"email":"b72@test.local","password":ok72},headers=ip()); chk("... et il permet de se connecter", c==200)
c,_,_,_=call("POST","/auth/register",{"email":"b73@test.local","password":ok72+"X"},headers=ip()); chk("73 octets refuse a l'inscription (pas de troncature silencieuse)", c==400)
c,_,_,_=call("POST","/auth/login",{"email":"b72@test.local","password":ok72+"X"},headers=ip()); chk("... et un mot de passe tronque n'ouvre pas le compte", c==401)
c,_,_,_=call("POST","/auth/change-password",{"currentPassword":ok72,"newPassword":"é"*37},token=call("POST","/auth/login",{"email":"b72@test.local","password":ok72},headers=ip())[1]["accessToken"],headers=ip()); chk("73 octets refuse au changement de mot de passe", c==400)

# ===== Sessions simultanees =====
c,l,_,_=call("POST","/auth/login",{"email":"actif@test.local","password":"Matrice-12345!"},headers=ip()); R=l["refreshToken"]
out=[]; 
def rf(): out.append(call("POST","/auth/refresh",{"refreshToken":R},headers=ip()))
th=[threading.Thread(target=rf) for _ in range(5)]; [t.start() for t in th]; [t.join() for t in th]
ok=[o for o in out if o[0]==200]
chk("5 renouvellements simultanes du meme jeton: un seul gagne", len(ok)==1, [o[0] for o in out])
nR=ok[0][1]["refreshToken"]; nA=ok[0][1]["accessToken"]
chk("la session n'est pas coupee par la simultaneite (pas de deconnexion involontaire)", call("GET","/subscriptions/me",token=nA)[0]==200 and call("POST","/auth/refresh",{"refreshToken":nR},headers=ip())[0]==200)
# deux appareils independants
d1=call("POST","/auth/login",{"email":"actif@test.local","password":"Matrice-12345!"},headers=ip())[1]; d2=call("POST","/auth/login",{"email":"actif@test.local","password":"Matrice-12345!"},headers=ip())[1]
r1=call("POST","/auth/refresh",{"refreshToken":d1["refreshToken"]},headers=ip())[0]; r2=call("POST","/auth/refresh",{"refreshToken":d2["refreshToken"]},headers=ip())[0]
chk("deux appareils renouvellent chacun leur session", (r1,r2)==(200,200))
time.sleep(21)
c,_,_,_=call("POST","/auth/refresh",{"refreshToken":R},headers=ip()); chk("rejeu d'un ancien jeton apres le delai de grace: refuse", c==401)
chk("... et toutes les sessions du compte sont coupees (vol presume)", call("GET","/subscriptions/me",token=nA)[0]==401)

# ===== SETUP_TOKEN (compatibilite) =====
c,_,_,_=call("POST","/setup/reset-password",{"email":"actif@test.local","newPassword":"Setup-Nouveau-123"},headers={**ip(),"x-setup-token":"mauvais"}); chk("SETUP_TOKEN faux refuse (403)", c==403)
n=len(mails()); c,_,_,_=call("POST","/setup/reset-password",{"email":"actif@test.local","newPassword":"Setup-Nouveau-123"},headers={**ip(),"x-setup-token":"setup-token-local-test-0123456789abcdefghijklmnop"}); chk("SETUP_TOKEN correct: mot de passe reinitialise", c==200)
chk("... avec notification par courriel", attend_mail("actif@test.local","a été modifié",n) is not None)

# ===== Journaux: aucun secret =====
time.sleep(1)
journal="".join(open(f).read() for f in glob.glob("/tmp/audtests/srv_*.log"))+psql("select detail_json from security_log").stdout
secrets=["AdminPass-12345","AdminPass2-12345","Matrice-12345!","Setup-Nouveau-123","setup-token-local-test","local-test-secret-which-is-long",SEC2,"eyJ","Bearer ","recuperation=",ok72]
trouves=[s for s in secrets if s in journal]
chk("aucun mot de passe, jeton, secret JWT/TOTP ni lien de recuperation dans les journaux", not trouves, trouves)
chk("le journal de securite contient les evenements attendus", all(e in psql("select string_agg(distinct event,',') from security_log").stdout for e in ["login_echec","mfa_active","compte_suspendu","jeton_renouvellement_reutilise","trop_de_requetes","setup_reinitialisation_ok"]), psql("select string_agg(distinct event,',') from security_log").stdout)
chk("retention configurable bornee (30 a 365 jours)", sh(f"{ENVSH}; SECURITY_LOG_RETENTION_DAYS=5 node -e \"console.log(require('./services/securityLog').retentionJours())\"",cwd=APP).stdout.strip()=="30")

json.dump({"ok":sum(RES),"total":len(RES)},open("/tmp/audtests/t6_part.json","w"))
print(f"\n== PARTIE 2: {sum(RES)}/{len(RES)} ==")
stop("A"); stop("B")
