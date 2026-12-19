# Phase 3, lot J: retour arriere securise (administrateurs avec double authentification), mode maintenance,
# conservation des donnees, controle avant publication (sauvegarde verifiee).
exec(open('/tmp/audtests/lib3.py').read())
APP_NEW=APP
def hash_js(pw):
    r=subprocess.run(["node","-e","console.log(require('bcryptjs').hashSync(process.argv[1],12))",pw],cwd=APP_NEW,capture_output=True,text=True); return r.stdout.strip()
def script(nom,*a,env=""):
    return sh(f"cd {APP_NEW}; {ENVSH}; {env} node scripts/{nom} {' '.join(a)}")
MAXSUB=[10**9]; MAXAUD=[10**9]
def empreinte():
    q=lambda s: val(s)
    return {
     "users": q("select count(*) from users"),
     "abonnements": q(f"select count(*)||':'||coalesce(md5(string_agg(id::text||statut||coalesce(expire_le,''),',' order by id)),'') from subscriptions where id <= {MAXSUB[0]}"),
     "coupons": q("select count(*)||':'||coalesce(md5(string_agg(id::text||selections_json||cote_combinee::text||coalesce(contenu_hash,''),',' order by id)),'') from coupons"),
     "resultats": q("select count(*)||':'||coalesce(md5(string_agg(coupon_id::text||gagne::text,',' order by coupon_id)),'') from coupon_results"),
     "rectifications": q("select count(*) from coupon_rectifications"),
     "audit": q(f"select count(*)||':'||coalesce(md5(string_agg(id::text||action,',' order by id)),'') from admin_audit_log where id <= {MAXAUD[0]}"),
     "comptes_md5": q("select md5(string_agg(id::text||email||role||statut_compte,',' order by id)) from users"),
    }
sh("pkill -f 'node server.js'"); time.sleep(1); clear_mail(); newdb("p3")
sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345' && node scripts/create-admin.js admin2@test.local 'AdminPass2-12345'",cwd=APP)
start(3081,name="A"); P=3081
# --- Etat de depart: 2 admins (l'un avec 2e facteur), abonnes, un suspendu, une inscription en attente, coupons + resultat + rectification
def mk(email,pw="Matrice-12345!"):
    return call("POST","/auth/register",{"email":email,"password":pw},headers=ip(),port=P)[1]
u_ok=mk("actif@test.local"); u_susp=mk("suspendu@test.local")
adm1=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=P)[1]
cs=call("POST","/auth/mfa/setup",token=adm1["accessToken"],port=P)[1]; SEC=cs["secret"]
act=call("POST","/auth/mfa/activate",{"code":totp(SEC)},token=adm1["accessToken"],headers=ip(),port=P)[1]; TADM=act["accessToken"]
chk("(depart) administrateur 1 avec double authentification active", val("select mfa_active from users where email='admin@test.local'")=="1")
call("PUT",f"/admin/users/{u_susp['user']['id']}/status",{"statut":"suspendu"},token=TADM,port=P)
psql(f"insert into users(email,password_hash,role,courriel_verifie_via) values('enattente@test.local','{hash_js('Attente-12345!')}','abonne','inscription')")
fut=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()+86400))
cid=call("POST","/coupons",{"palierCote":5,"coteCombinee":5.5,"probabiliteCombinee":0.2,"selections":[{"match":"A vs B","cote":2.3}],"premierCoupEnvoi":fut},token=TADM,port=P)[1]["coupon"]["id"]
call("POST","/coupons/result",{"couponId":cid,"gagne":False},token=TADM,port=P)
call("POST",f"/admin/coupons/{cid}/rectification",{"gagne":True,"motif":"Erreur de saisie du resultat officiel"},token=TADM,port=P)
H_susp=val("select password_hash from users where email='suspendu@test.local'")
MAXSUB[0]=int(val("select max(id) from subscriptions")); MAXAUD[0]=int(val("select max(id) from admin_audit_log")); AVANT=empreinte(); print("empreinte avant:",AVANT)
chk("(depart) donnees presentes: 4+ comptes, abonnements, coupon, resultat, rectification", int(AVANT["users"])>=5 and AVANT["coupons"].startswith("1:") and AVANT["rectifications"]=="1")
r=script("retour-arriere.js","etat"); chk("retour-arriere etat: lecture seule", r.returncode==0 and '"admins_mfa_actifs":1' in r.stdout, r.stdout.strip())
AVANT_ETAT=empreinte()

# --- Sans precaution: le danger est reel (demonstration sur l'ANCIEN serveur, avant preparation)
stop("A")
APP="/tmp/old2632"
start(3090,name="OLD")
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=3090)
c2,_,_,_=call("GET","/admin/plans",token=l.get("accessToken"),port=3090)
c3,_,_,_=call("POST","/auth/login",{"email":"suspendu@test.local","password":"Matrice-12345!"},headers=ip(),port=3090)
chk("SANS preparation: l'ancien serveur ouvre l'administration au mot de passe seul (le danger existe)", c==200 and c2==200, (c,c2))
chk("SANS preparation: un compte suspendu se reconnecte sur l'ancien serveur (le danger existe)", c3==200, c3)
stop("OLD")

# --- Avec preparation
APP=APP_NEW
r=script("retour-arriere.js","preparer"); chk("preparer: 1 administrateur 2e facteur et 1 compte suspendu + 1 non verifie neutralises", "1 administrateur(s)" in r.stdout and "2 compte(s)" in r.stdout, r.stdout.strip().splitlines()[0])
chk("role d'origine conserve (role_avant_retour)", val("select role_avant_retour from users where email='admin@test.local'")=="administrateur")
chk("l'administrateur sans 2e facteur n'est pas touche par defaut", val("select role from users where email='admin2@test.local'")=="administrateur")
chk("sessions de l'administrateur 1 coupees", val("select count(*) from refresh_tokens where user_id=(select id from users where email='admin@test.local')")=="0")
APP="/tmp/old2632"; start(3090,name="OLD")
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=3090)
chk("ancien serveur: l'administrateur 1 se connecte mais n'est plus administrateur", c==200 and l["user"]["role"]=="abonne", l.get("user",{}).get("role"))
chk("ancien serveur: AUCUN acces administrateur sans 2e facteur (403)", call("GET","/admin/plans",token=l["accessToken"],port=3090)[0]==403 and call("GET","/admin/security-log",token=l["accessToken"],port=3090)[0]==403)
chk("ancien serveur: l'ancienne session (jeton de TADM) est coupee", call("GET","/admin/plans",token=TADM,port=3090)[0]==401)
chk("ancien serveur: compte suspendu ne se reconnecte plus (401)", call("POST","/auth/login",{"email":"suspendu@test.local","password":"Matrice-12345!"},headers=ip(),port=3090)[0]==401)
chk("ancien serveur: inscription en attente ne se connecte pas (401)", call("POST","/auth/login",{"email":"enattente@test.local","password":"Attente-12345!"},headers=ip(),port=3090)[0]==401)
c,l2,_,_=call("POST","/auth/login",{"email":"admin2@test.local","password":"AdminPass2-12345"},headers=ip(),port=3090)
chk("ancien serveur: l'administrateur SANS 2e facteur garde son acces (comportement d'avant)", c==200 and call("GET","/admin/plans",token=l2["accessToken"],port=3090)[0]==200)
c,l3,_,_=call("POST","/auth/login",{"email":"actif@test.local","password":"Matrice-12345!"},headers=ip(),port=3090)
chk("ancien serveur: un abonne normal continue a fonctionner (coupons)", c==200 and call("GET","/subscriptions/me",token=l3["accessToken"],port=3090)[0]==200)
c,perf,_,_=call("GET","/coupons/performance",port=3090); chk("ancien serveur: l'historique de performance est lisible", c==200 and len(perf["historique"])==1)
chk("ancien serveur: donnees intactes pendant le retour arriere (comptes, abonnements, coupons, resultats, rectifications, audit)", {k:v for k,v in empreinte().items() if k!="comptes_md5"}=={k:v for k,v in AVANT.items() if k!="comptes_md5"}, empreinte())
stop("OLD"); APP=APP_NEW
# cas: mot de passe du suspendu reinitialise entre-temps par le proprietaire
r=sh(f"cd {APP_NEW}; {ENVSH}; NEW_PASSWORD='Reinit-Proprio-123' node scripts/reset-password.js suspendu@test.local")
chk("reinitialisation par script pendant le retour arriere: le marqueur de blocage est remplace", r.returncode==0 and val("select hash_avant_retour is null from users where email='suspendu@test.local'")=="t", r.stdout.strip()+r.stderr.strip())
r=script("retour-arriere.js","restaurer"); chk("restaurer: role administrateur et comptes remis en etat", "1 role(s)" in r.stdout, r.stdout.strip().splitlines()[0])
start(3081,name="A")
chk("apres retour a 26.5.0: role administrateur 1 restaure", val("select role from users where email='admin@test.local'")=="administrateur" and val("select role_avant_retour is null from users where email='admin@test.local'")=="t")
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=P); chk("...et la double authentification est de nouveau exigee (mfaRequired)", c==200 and l.get("mfaRequired") is True and "accessToken" not in l)
psql("update users set mfa_dernier_pas=0 where email='admin@test.local'")
v=call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":totp(SEC)},headers=ip(),port=P)[1]
chk("...avec le 2e facteur: acces administrateur retabli", call("GET","/admin/users",token=v["accessToken"],port=P)[0]==200)
c,_,_,_=call("POST","/auth/login",{"email":"suspendu@test.local","password":"Reinit-Proprio-123"},headers=ip(),port=P); chk("compte suspendu avec mot de passe reinitialise: nouveau mot de passe conserve (suspendu: 403)", c==403, c)
chk("compte non verifie: son hachage d'origine est restitue", val("select password_hash from users where email='enattente@test.local'")!="!retour-arriere-compte-suspendu" and call("POST","/auth/login",{"email":"enattente@test.local","password":"Attente-12345!"},headers=ip(),port=P)[0]==200)
APRES=empreinte(); chk("donnees conservees apres l'aller-retour complet (comptes, abonnements, coupons, resultats, rectifications)", {k:APRES[k] for k in ("abonnements","coupons","resultats","rectifications","audit")}=={k:AVANT[k] for k in ("abonnements","coupons","resultats","rectifications","audit")} and APRES["users"]==AVANT["users"], (APRES,AVANT))
chk("le role 'administrateur' revient, comptes_md5 identique hors changement de mot de passe", APRES["comptes_md5"]==AVANT["comptes_md5"])
# 2e passage: --tous-les-admins et idempotence
r=script("retour-arriere.js","preparer","--tous-les-admins"); r2=script("retour-arriere.js","preparer","--tous-les-admins")
chk("preparer --tous-les-admins: les 2 administrateurs neutralises; rejouer ne change rien (idempotent)", val("select count(*) from users where role_avant_retour='administrateur'")=="2" and "0 administrateur(s)" in r2.stdout, r2.stdout.strip().splitlines()[0])
script("retour-arriere.js","restaurer"); chk("restaurer: tout revient", val("select count(*) from users where role='administrateur'")=="2" and val("select count(*) from users where role_avant_retour is not null")=="0")
stop("A")

# --- Mode maintenance
start(3091,extra="export MAINTENANCE_MODE=true;",name="C"); PC=3091
rl0=val("select count(*) from rate_limits"); sl0=val("select count(*) from security_log")
c,j,hd,_=call("GET","/health",port=PC); chk("maintenance: /health repond 200 avec maintenance:true", c==200 and j.get("maintenance") is True, j)
rep=[call("GET","/subscriptions/plans",port=PC),call("POST","/auth/login",{"email":"a@b.cc","password":"x"},port=PC),call("POST","/auth/register",{"email":"a@b.cc","password":"x"*12},port=PC),call("GET","/coupons/performance",port=PC),call("POST","/payments/paypal/webhook",{},port=PC),call("GET","/ready",port=PC),call("GET","/admin/users",port=PC)]
chk("maintenance: toutes les autres routes (publiques, comptes, webhooks, admin) repondent 503 'maintenance'", all(r[0]==503 and r[1].get("code")=="maintenance" for r in rep), [r[0] for r in rep])
chk("maintenance: en-tete Retry-After", rep[0][2].get("Retry-After")=="300", rep[0][2].get("Retry-After"))
chk("maintenance: aucune ecriture en base (limites, journal)", val("select count(*) from rate_limits")==rl0 and val("select count(*) from security_log")==sl0)
chk("maintenance: alerte au demarrage", "maintenance_active" in open("/tmp/audtests/srv_C.log").read())
stop("C")
start(3081,name="A"); c,j,_,_=call("GET","/health",port=3081); chk("sans la variable: service rouvert, pas de champ maintenance", c==200 and "maintenance" not in j and call("GET","/subscriptions/plans",port=3081)[0]==200)

# --- Controle avant publication (sauvegarde verifiee)
URL="postgres://postgres@localhost:5544/p3?host=/tmp"; ADM="postgres://postgres@localhost:5544/postgres?host=/tmp"
sh("rm -rf /tmp/sauv_pf")
r=sh(f"cd {APP_NEW}; BACKUP_DIR=/tmp/sauv_pf DATABASE_URL='{URL}' ADMIN_DATABASE_URL='{ADM}' ./scripts/preflight-deploiement.sh")
chk("preflight: sauvegarde + restauration de controle + migrations => PRET (code 0)", r.returncode==0 and "PRET" in r.stdout and "RESTAURATION VALIDEE" in r.stdout, r.stdout.strip().splitlines()[-1:])
r=sh(f"cd {APP_NEW}; BACKUP_DIR=/tmp/sauv_pf DATABASE_URL='postgres://postgres@localhost:5544/inexistante?host=/tmp' ADMIN_DATABASE_URL='{ADM}' ./scripts/preflight-deploiement.sh")
chk("preflight: base source inaccessible => ARRET (code 1), rien n'est publie", r.returncode==1 and "ARRET" in r.stderr, r.stderr.strip()[-100:])
r=sh(f"cd {APP_NEW}; BACKUP_DIR=/tmp/sauv_pf DATABASE_URL='{URL}' ADMIN_DATABASE_URL='postgres://postgres@localhost:5999/postgres?host=/tmp' ./scripts/preflight-deploiement.sh")
chk("preflight: serveur de restauration injoignable => ARRET (code 1)", r.returncode==1 and "ARRET" in r.stderr, r.stderr.strip()[-100:])
r=sh(f"cd {APP_NEW}; env -u DATABASE_URL ./scripts/preflight-deploiement.sh")
chk("preflight: variables manquantes => refuse", r.returncode!=0)
fic=sorted(__import__('glob').glob('/tmp/sauv_pf/*.dump'))[0]; open(fic,"ab").write(b"corruption")
r=sh(f"cd {APP_NEW}; sha256sum -c {fic}.sha256")
chk("une sauvegarde alteree est detectee par son empreinte", r.returncode!=0)
stop("A")
sys.exit(0 if summary("LOT J") else 1)
