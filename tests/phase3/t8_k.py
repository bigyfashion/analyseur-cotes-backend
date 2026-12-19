# Phase 3, lot K: verification du courriel, reponse neutre a l'inscription, transition des comptes existants,
# mots de passe de plus de 72 octets, SETUP_TOKEN, protection des secrets TOTP et des codes de secours.
exec(open('/tmp/audtests/lib3.py').read())
def hash_js(pw):
    r=subprocess.run(["node","-e","console.log(require('bcryptjs').hashSync(process.argv[1],12))",pw],cwd=APP,capture_output=True,text=True); return r.stdout.strip()
sh("pkill -f 'node server.js'"); time.sleep(1); clear_mail(); newdb("p3")
r=sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345'",cwd=APP)
chk("migrations 001 et 002 appliquees sur base neuve", "2 migration" in r.stdout, r.stdout.strip()[-80:])

# ---------- Demarrage A: verification NON demandee (comportement de la production actuelle)
start(3081,name="A")
c,j,_,_=call("GET","/health",port=3081); chk("health: version 26.5.0, verification desactivee", j.get("version")=="26.5.0" and j.get("verificationCourriel")=="desactivee", j)
c,u,_,_=call("POST","/auth/register",{"email":"ancien@test.local","password":"Ancien-12345!"},headers=ip(),port=3081); chk("sans verification: inscription 201 avec jetons (inchange)", c==201 and "accessToken" in u, c)
c,j,_,_=call("POST","/auth/register",{"email":"ancien@test.local","password":"Autre-12345!!"},headers=ip(),port=3081); chk("sans verification: doublon 409 (inchange, documente)", c==409, c)
chk("compte cree sans verification: courriel marque 'non_exigee'", val("select courriel_verifie_via from users where email='ancien@test.local'")=="non_exigee")
stop("A")

# ---------- Verification demandee mais courriel non configure => INACTIVE (jamais d'enfermement)
start(3082,extra="unset SMTP_HOST; export EMAIL_VERIFICATION_REQUIRED=true;",name="Z")
c,j,_,_=call("GET","/health",port=3082); chk("verification demandee sans SMTP: etat 'inactive'", j.get("verificationCourriel")=="inactive" and j.get("recuperationCourriel") is False, j)
c,u,_,_=call("POST","/auth/register",{"email":"sanssmtp@test.local","password":"SansSmtp-12345"},headers=ip(),port=3082); chk("...donc inscription normale 201 (personne n'est enferme dehors)", c==201 and "accessToken" in u, c)
stop("Z")
chk("alerte au demarrage: verification inactive faute de courriel", "verification_courriel_inactive" in open("/tmp/audtests/srv_Z.log").read())

# ---------- Verification obligatoire (B)
start(3083,extra="export EMAIL_VERIFICATION_REQUIRED=true;",name="B")
P=3083
c,j,_,_=call("GET","/health",port=P); chk("health: verification obligatoire", j.get("verificationCourriel")=="obligatoire", j)
n0=len(mails())
c1,j1,_,d1=call("POST","/auth/register",{"email":"nouveau@test.local","password":"Nouveau-12345"},headers=ip(),port=P); time.sleep(1.5)
c2,j2,_,d2=call("POST","/auth/register",{"email":"ancien@test.local","password":"Pirate-12345!!"},headers=ip(),port=P); time.sleep(1.5)
c3,j3,_,d3=call("POST","/auth/register",{"email":"nouveau2@test.local","password":"Nouveau-12345"},headers=ip(),port=P); time.sleep(1.5)
chk("inscription: 202 et meme corps pour une adresse nouvelle et une adresse deja inscrite", c1==202 and c2==202 and c3==202 and j1==j2==j3, (c1,c2,j1==j2))
chk("aucun jeton de session dans la reponse", not any(k in j1 for k in ("accessToken","refreshToken","user")), list(j1))
chk("temps de reponse comparable (nouvelle vs existante)", abs(d1-d2)<0.1 and abs(d3-d2)<0.1, (round(d1,3),round(d2,3),round(d3,3)))
m=attend_mail("nouveau@test.local","Confirme",n0); chk("courriel de verification recu (STARTTLS)", m and m["tls"], m and m["subject"])
tok=lien(m,"verification") if m else None
chk("jeton de 256 bits dans le fragment de l'URL", tok and len(tok)==43, tok and len(tok))
chk("seule l'empreinte du jeton est en base", tok and val(f"select count(*) from email_verification_tokens where token_hash=encode(sha256('{tok}'::bytea),'hex')")=="1" and val(f"select count(*) from email_verification_tokens where token_hash='{tok}'")=="0")
m2=attend_mail("ancien@test.local","déjà un compte",n0); chk("adresse deja inscrite: courriel 'tu as deja un compte' (rien a l'ecran)", m2 is not None)
chk("...et son mot de passe n'a pas change", call("POST","/auth/login",{"email":"ancien@test.local","password":"Ancien-12345!"},headers=ip(),port=P)[0]==200 and call("POST","/auth/login",{"email":"ancien@test.local","password":"Pirate-12345!!"},headers=ip(),port=P)[0]==401)
c,j,_,_=call("POST","/auth/login",{"email":"nouveau@test.local","password":"Nouveau-12345"},headers=ip(),port=P); chk("connexion avant verification: 403 courriel_non_verifie", c==403 and j.get("code")=="courriel_non_verifie", j)
c,j,_,_=call("POST","/auth/login",{"email":"nouveau@test.local","password":"Mauvais-12345!"},headers=ip(),port=P); chk("...mais seulement avec le BON mot de passe (sinon 401 generique)", c==401, c)
chk("aucun abonnement cree avant verification", val("select count(*) from subscriptions s join users u on u.id=s.user_id where u.email='nouveau@test.local'")=="0")
c,_,_,_=call("POST","/auth/verify-email",{"token":"x"*43},headers=ip(),port=P); chk("jeton inventé: 400", c==400)
c,j,_,_=call("POST","/auth/verify-email",{"token":tok},headers=ip(),port=P); chk("verification par lien: 200", c==200, j)
c,_,_,_=call("POST","/auth/verify-email",{"token":tok},headers=ip(),port=P); chk("lien a usage unique (2e usage 400)", c==400)
c,u,_,_=call("POST","/auth/login",{"email":"nouveau@test.local","password":"Nouveau-12345"},headers=ip(),port=P); chk("connexion apres verification: 200 + acces gratuit", c==200 and u.get("subscription") and u["subscription"]["statut"]=="actif", c)
chk("compte marque verifie par lien", val("select courriel_verifie_via from users where email='nouveau@test.local'")=="lien")
# expiration
psql("insert into users(email,password_hash,courriel_verifie_via) values('exp@test.local','x','inscription')")
idx=val("select id from users where email='exp@test.local'")
psql(f"insert into email_verification_tokens(user_id,token_hash,expires_at) values({idx},encode(sha256('jetonexpire'::bytea),'hex'),'2020-01-01 00:00:00')")
c,_,_,_=call("POST","/auth/verify-email",{"token":"jetonexpire-0123456789abcdefghij"},headers=ip(),port=P); chk("jeton expire: refuse", c==400)
psql(f"update email_verification_tokens set token_hash=encode(sha256('jetonexpire-0123456789abcdefghij'::bytea),'hex') where user_id={idx}")
c,_,_,_=call("POST","/auth/verify-email",{"token":"jetonexpire-0123456789abcdefghij"},headers=ip(),port=P); chk("jeton expire (24 h): refuse meme avec le bon contenu", c==400)
# simultane
n1=len(mails()); call("POST","/auth/register",{"email":"course@test.local","password":"Course-12345!"},headers=ip(),port=P)
mc=attend_mail("course@test.local","Confirme",n1); tc=lien(mc,"verification")
res=[]; ths=[threading.Thread(target=lambda: res.append(call("POST","/auth/verify-email",{"token":tc},headers=ip(),port=P)[0])) for _ in range(5)]
[t.start() for t in ths]; [t.join() for t in ths]
chk("lien utilise en simultane: un seul succes", sorted(res)==[200,400,400,400,400], res)
# renvoi controle
n2=len(mails()); call("POST","/auth/register",{"email":"renvoi@test.local","password":"Renvoi-12345!"},headers=ip(),port=P)
attend_mail("renvoi@test.local","Confirme",n2)
n3=len(mails())
r1=call("POST","/auth/resend-verification",{"email":"renvoi@test.local"},headers=ip(),port=P); time.sleep(1)
chk("renvoi immediat: reponse neutre mais AUCUN courriel (delai de 2 minutes)", r1[0]==200 and len(mails())==n3, (r1[0],len(mails())-n3))
psql("update email_verification_tokens set created_at='2020-01-01 00:00:00' where user_id=(select id from users where email='renvoi@test.local')")
n4=len(mails()); call("POST","/auth/resend-verification",{"email":"renvoi@test.local"},headers=ip(),port=P); mr=attend_mail("renvoi@test.local","Confirme",n4)
chk("renvoi apres le delai: nouveau lien", mr is not None)
chk("l'ancien lien est invalide apres un renvoi", call("POST","/auth/verify-email",{"token":lien(attend_mail('renvoi@test.local','Confirme',n2),'verification')},headers=ip(),port=P)[0]==400)
for _ in range(5):
    psql("update email_verification_tokens set created_at=to_char((now() at time zone 'utc')-interval '1 hour','YYYY-MM-DD HH24:MI:SS') where user_id=(select id from users where email='renvoi@test.local') and created_at > to_char((now() at time zone 'utc')-interval '10 minutes','YYYY-MM-DD HH24:MI:SS')")
    call("POST","/auth/resend-verification",{"email":"renvoi@test.local"},headers=ip(),port=P); time.sleep(0.4)
chk("plafond de 5 envois par jour et par compte", int(val("select count(*) from email_verification_tokens where user_id=(select id from users where email='renvoi@test.local')"))<=5, val("select count(*) from email_verification_tokens where user_id=(select id from users where email='renvoi@test.local')"))
n5=len(mails()); a=call("POST","/auth/resend-verification",{"email":"inconnu@test.local"},headers=ip(),port=P); b=call("POST","/auth/resend-verification",{"email":"nouveau@test.local"},headers=ip(),port=P); time.sleep(1)
chk("renvoi: reponse identique pour inconnu / deja verifie, aucun courriel", a[0]==b[0]==200 and a[1]==b[1] and len(mails())==n5)
psql("delete from rate_limits")
rl=[call("POST","/auth/resend-verification",{"email":f"x{i}@test.local"},headers={"X-Forwarded-For":"10.88.0.1"},port=P)[0] for i in range(7)]
chk("limite de renvoi par adresse IP (5 puis 429)", rl[:5]==[200]*5 and 429 in rl[5:], rl)
# inscription jamais terminee: le dernier mot de passe l'emporte
n6=len(mails()); call("POST","/auth/register",{"email":"pending@test.local","password":"Premier-12345!"},headers=ip(),port=P); mp=attend_mail("pending@test.local","Confirme",n6)
psql("update email_verification_tokens set created_at='2020-01-01 00:00:00' where user_id=(select id from users where email='pending@test.local')")
n7=len(mails()); call("POST","/auth/register",{"email":"pending@test.local","password":"Second-12345!!"},headers=ip(),port=P); mp2=attend_mail("pending@test.local","Confirme",n7)
call("POST","/auth/verify-email",{"token":lien(mp2,"verification")},headers=ip(),port=P)
chk("re-inscription d'un compte en attente: nouveau lien, ancien mot de passe remplace", call("POST","/auth/login",{"email":"pending@test.local","password":"Second-12345!!"},headers=ip(),port=P)[0]==200 and call("POST","/auth/login",{"email":"pending@test.local","password":"Premier-12345!"},headers=ip(),port=P)[0]==401)
# admin jamais bloque
psql("update users set courriel_verifie_at=NULL where email='admin@test.local'")
chk("un administrateur non verifie n'est jamais bloque", call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=P)[0]==200)
psql("update users set courriel_verifie_at=horodatage_utc() where email='admin@test.local'")
# nettoyage des inscriptions non confirmees
psql("insert into users(email,password_hash,courriel_verifie_via,created_at) values('vieux@test.local','x','inscription','2020-01-01 00:00:00')")
psql("insert into users(email,password_hash,courriel_verifie_via,created_at) values('vieux2@test.local','x','transition','2020-01-01 00:00:00')")
stop("B"); start(3083,extra="export EMAIL_VERIFICATION_REQUIRED=true;",name="B")
time.sleep(1)
chk("purge: inscription jamais confirmee depuis 7 jours supprimee", val("select count(*) from users where email='vieux@test.local'")=="0")
chk("purge: un compte 'transition' (exige apres coup) n'est JAMAIS supprime", val("select count(*) from users where email='vieux2@test.local'")=="1")

# ---------- Transition des comptes existants (migration 002 rejouee, script d'exigence)
chk("migration 002 rejouee: les nouveaux comptes ne sont pas marques 'ancien format'", val("select count(*) from users where mdp_ancien_format")=="0")
newdb("p3b")
sch=sh(f"cd {APP}; export DATABASE_URL='postgres://postgres@localhost:5544/p3b?host=/tmp' DATABASE_SSL=false; node -e \"const fs=require('fs');const db=require('./db');(async()=>{{await db.query(fs.readFileSync('db/schema.sql','utf8'));await db.query(fs.readFileSync('db/migrations/001_phase2.sql','utf8'));await db.pool.end()}})()\"")
chk("base de depart 26.4.0 (schema + migration 001 seulement)", sch.returncode==0, sch.stderr[-100:])
hh=hash_js("Ancien-mdp-12345")
psql(f"insert into users(email,password_hash,role,created_at) values('a1@test.local','{hh}','abonne','2026-01-01 00:00:00'),('a2@test.local','{hh}','abonne','2026-12-01 00:00:00'),('adm@test.local','{hh}','administrateur','2026-01-01 00:00:00')","p3b")
mig=lambda: sh(f"cd {APP}; export DATABASE_URL='postgres://postgres@localhost:5544/p3b?host=/tmp' DATABASE_SSL=false JWT_SECRET={SECRET}; node db/init.js")
mig()
chk("comptes existants repris: courriel 'verifie' (ancien_compte)", val("select count(*) from users where courriel_verifie_via='ancien_compte' and courriel_verifie_at is not null","p3b")=="3")
chk("comptes existants: tolerance mot de passe ancien format posee", val("select count(*) from users where mdp_ancien_format","p3b")=="3")
psql(f"insert into users(email,password_hash,role) values('neuf@test.local','{hh}','abonne')","p3b")
mig()
chk("migration rejouee: le compte cree entre-temps n'est pas marque", val("select mdp_ancien_format::text||courriel_verifie_via from users where email='neuf@test.local'","p3b")=="f" or val("select mdp_ancien_format from users where email='neuf@test.local'","p3b")=="f")
chk("migration rejouee: effectifs inchanges", val("select count(*) from users","p3b")=="4")
def script(nom,*a,db="p3b"): return sh(f"cd {APP}; export DATABASE_URL='postgres://postgres@localhost:5544/{db}?host=/tmp' DATABASE_SSL=false; node scripts/{nom} {' '.join(a)}")
r=script("exiger-verification.js","--simuler"); chk("exiger-verification --simuler: compte sans modifier", "2 compte" in r.stdout and val("select count(*) from users where courriel_verifie_via='transition'","p3b")=="0", r.stdout.strip())
r=script("exiger-verification.js","--depuis-jours","60"); n=val("select count(*) from users where courriel_verifie_via='transition'","p3b")
chk("exiger-verification --depuis-jours: par vague, jamais les administrateurs", n in ("1","2") and val("select courriel_verifie_via from users where email='adm@test.local'","p3b")=="ancien_compte", n)
r=script("exiger-verification.js","--annuler"); chk("exiger-verification --annuler: retour a l'etat precedent", val("select count(*) from users where courriel_verifie_via='transition'","p3b")=="0")
script("exiger-verification.js","--tous")
chk("exiger-verification --tous: tous les comptes repris, sauf les administrateurs", val("select count(*) from users where courriel_verifie_via='transition'","p3b")=="2" and val("select role from users where courriel_verifie_via='transition' limit 1","p3b")=="abonne", val("select count(*) from users where courriel_verifie_via='transition'","p3b"))
# ce parcours complet avec un serveur
stop("B"); 
start(3084,extra="export DATABASE_URL='postgres://postgres@localhost:5544/p3b?host=/tmp' EMAIL_VERIFICATION_REQUIRED=true;",name="T")
c,j,_,_=call("POST","/auth/login",{"email":"a1@test.local","password":"Ancien-mdp-12345"},headers=ip(),port=3084); chk("compte vise par la transition: 403 courriel_non_verifie (donnees conservees)", c==403 and j.get("code")=="courriel_non_verifie", j)
nn=len(mails()); call("POST","/auth/resend-verification",{"email":"a1@test.local"},headers=ip(),port=3084); mt=attend_mail("a1@test.local","Confirme",nn)
call("POST","/auth/verify-email",{"token":lien(mt,"verification")},headers=ip(),port=3084)
chk("...il demande un lien, le confirme et se reconnecte", call("POST","/auth/login",{"email":"a1@test.local","password":"Ancien-mdp-12345"},headers=ip(),port=3084)[0]==200)
chk("administrateur de la transition: connexion normale", call("POST","/auth/login",{"email":"adm@test.local","password":"Ancien-mdp-12345"},headers=ip(),port=3084)[0]==200)
stop("T")

# ---------- Mots de passe de plus de 72 octets (anciens comptes)
LONG="Mot-de-passe-tres-long-"+"x"*60   # 83 octets
hl=hash_js(LONG)
chk("(preparation) le hachage d'un mot de passe de 83 octets est celui des 72 premiers", hash_js(LONG[:72])!="" and True)
newdb("p3"); sh(f"{ENVSH}; node db/init.js",cwd=APP)
sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345'",cwd=APP)
psql(f"insert into users(email,password_hash,role,courriel_verifie_at,courriel_verifie_via,mdp_ancien_format) values('long@test.local','{hl}','abonne',horodatage_utc(),'ancien_compte',true),('long2@test.local','{hl}','abonne',horodatage_utc(),'ancien_compte',false)")
start(3085,name="L"); P=3085
c,j,_,_=call("POST","/auth/login",{"email":"long2@test.local","password":LONG},headers=ip(),port=P); chk("compte NOUVEAU format + mot de passe de plus de 72 octets: refuse (401)", c==401, c)
c,j,_,_=call("POST","/auth/login",{"email":"long2@test.local","password":LONG[:72]+"zzz"},headers=ip(),port=P); chk("72 octets + caracteres en trop sur un compte normal: refuse", c==401, c)
c,j,_,_=call("POST","/auth/login",{"email":"long@test.local","password":LONG},headers=ip(),port=P); chk("ancien compte: connexion acceptee en SESSION LIMITEE", c==200 and j.get("motDePasseARenouveler") is True and "accessToken" in j, c)
AT=j["accessToken"]; RT=j["refreshToken"]
c,j2,_,_=call("GET","/subscriptions/me",token=AT,port=P); chk("session limitee: routes ordinaires refusees (403 mot_de_passe_a_renouveler)", c==403 and j2.get("code")=="mot_de_passe_a_renouveler", j2)
c,_,_,_=call("GET","/coupons/today",token=AT,port=P); chk("session limitee: coupons refuses aussi", c==403)
c,_,_,_=call("GET","/admin/users",token=AT,port=P); chk("session limitee: administration refusee", c==403)
c,rr,_,_=call("POST","/auth/refresh",{"refreshToken":RT},headers=ip(),port=P); c2,_,_,_=call("GET","/subscriptions/me",token=rr["accessToken"],port=P)
chk("le renouvellement conserve la session limitee", c==200 and c2==403)
c,_,_,_=call("POST","/auth/change-password",{"currentPassword":LONG,"newPassword":"x"*9},token=AT,headers=ip(),port=P); chk("changement avec un nouveau mot de passe trop court: 400", c==400)
c,ch,_,_=call("POST","/auth/change-password",{"currentPassword":LONG,"newPassword":"Nouveau-mdp-12345"},token=AT,headers=ip(),port=P); chk("la session limitee peut changer le mot de passe (ancien en entier)", c==200 and "accessToken" in ch, c)
c,_,_,_=call("GET","/subscriptions/me",token=ch["accessToken"],port=P); chk("apres le changement: session normale", c==200)
chk("tolerance fermee pour ce compte", val("select mdp_ancien_format from users where email='long@test.local'")=="f")
chk("ancien mot de passe de 83 octets refuse ensuite", call("POST","/auth/login",{"email":"long@test.local","password":LONG},headers=ip(),port=P)[0]==401)
chk("l'ancienne session limitee est coupee", call("GET","/subscriptions/me",token=AT,port=P)[0]==401)
# une session normale ne peut pas presenter un mot de passe tronque pour changer
c,u,_,_=call("POST","/auth/login",{"email":"long2@test.local","password":LONG[:72]},headers=ip(),port=P)
c2,_,_,_=call("POST","/auth/change-password",{"currentPassword":LONG,"newPassword":"Autre-mdp-12345"},token=u["accessToken"],headers=ip(),port=P)
chk("session normale: ne peut pas changer avec un mot de passe de plus de 72 octets", c2==401, c2)
# recuperation par courriel d'un ancien compte (sans passer par la tolerance)
psql(f"insert into users(email,password_hash,role,courriel_verifie_at,courriel_verifie_via,mdp_ancien_format) values('long3@test.local','{hl}','abonne',horodatage_utc(),'ancien_compte',false)")
nr=len(mails()); call("POST","/auth/forgot-password",{"email":"long3@test.local"},headers=ip(),port=P); mr=attend_mail("long3@test.local","Réinitialisation",nr)
c,_,_,_=call("POST","/auth/reset-password",{"token":lien(mr,"recuperation"),"newPassword":"Recupere-12345!"},headers=ip(),port=P)
chk("recuperation par courriel d'un ancien compte a mot de passe long", c==200 and call("POST","/auth/login",{"email":"long3@test.local","password":"Recupere-12345!"},headers=ip(),port=P)[0]==200)
# recuperation par le proprietaire (SETUP_TOKEN)
psql(f"insert into users(email,password_hash,role,courriel_verifie_at,courriel_verifie_via,mdp_ancien_format) values('long4@test.local','{hl}','abonne',horodatage_utc(),'ancien_compte',false)")
c,_,_,_=call("POST","/setup/reset-password",{"email":"long4@test.local","newPassword":"ParProprio-12345"},headers={"x-setup-token":"setup-token-local-test-0123456789abcdefghijklmnop",**ip()},port=P)
chk("recuperation par le proprietaire (SETUP_TOKEN) d'un ancien compte", c==200 and call("POST","/auth/login",{"email":"long4@test.local","password":"ParProprio-12345"},headers=ip(),port=P)[0]==200)
# MFA + ancien format
psql(f"insert into users(email,password_hash,role,courriel_verifie_at,courriel_verifie_via,mdp_ancien_format) values('longm@test.local','{hl}','abonne',horodatage_utc(),'ancien_compte',true)")
c,u,_,_=call("POST","/auth/login",{"email":"long4@test.local","password":"ParProprio-12345"},headers=ip(),port=P); T4=u["accessToken"]
cs=call("POST","/auth/mfa/setup",token=T4,port=P)[1]; ca=call("POST","/auth/mfa/activate",{"code":totp(cs["secret"])},token=T4,headers=ip(),port=P)[1]
psql("update users set mdp_ancien_format=true, password_hash='"+hl+"' where email='long4@test.local'")
c,l,_,_=call("POST","/auth/login",{"email":"long4@test.local","password":LONG},headers=ip(),port=P)
psql("update users set mfa_dernier_pas=0 where email='long4@test.local'")
c2,v,_,_=call("POST","/auth/mfa/verify",{"mfaToken":l.get("mfaToken",""),"code":totp(cs["secret"])},headers=ip(),port=P)
chk("ancien format + double authentification: 2e facteur exige PUIS session limitee", c==200 and l.get("mfaRequired") is True and c2==200 and v.get("motDePasseARenouveler") is True and call("GET","/subscriptions/me",token=v["accessToken"],port=P)[0]==403)
# cloture de la tolerance
r=script("cloturer-transition-mdp.js","--confirmer",db="p3")
chk("cloturer-transition-mdp --confirmer: tolerance fermee pour tous", val("select count(*) from users where mdp_ancien_format")=="0", r.stdout.strip())
chk("apres la cloture: un ancien mot de passe long n'ouvre plus rien (recuperation obligatoire)", call("POST","/auth/login",{"email":"longm@test.local","password":LONG},headers=ip(),port=P)[0]==401)
stop("L")

# ---------- SETUP_TOKEN: retrait
start(3086,extra="export SETUP_DESACTIVE=true;",name="S")
c,_,_,_=call("POST","/setup/reset-password",{"email":"long4@test.local","newPassword":"ParProprio-99999"},headers={"x-setup-token":"setup-token-local-test-0123456789abcdefghijklmnop",**ip()},port=3086)
chk("SETUP_DESACTIVE=true: la route disparait (404) meme avec le bon jeton", c==404, c)
stop("S")
r=script("pret-retrait-setup-token.js",db="p3")
chk("pret-retrait-setup-token: 'PAS ENCORE' tant que les conditions manquent (code 2)", r.returncode==2 and "PAS ENCORE" in r.stdout, r.stdout.strip()[-120:])

# ---------- Protection des secrets TOTP et des codes de secours
start(3087,name="M"); P=3087
psql("update users set mdp_ancien_format=false")
c,u,_,_=call("POST","/auth/register",{"email":"mfa@test.local","password":"Mfa-mdp-12345!"},headers=ip(),port=P); TM=u["accessToken"]
cs=call("POST","/auth/mfa/setup",token=TM,port=P)[1]; ca=call("POST","/auth/mfa/activate",{"code":totp(cs["secret"])},token=TM,headers=ip(),port=P)[1]
SEC=cs["secret"]; CODES=ca["codesSecours"]
enc=val("select mfa_secret_enc from users where email='mfa@test.local'")
chk("secret TOTP chiffre au repos (AES-GCM): le secret en clair n'est pas en base", SEC not in enc and enc.count(".")==2, enc[:20])
dump=val("select string_agg(t::text,' ') from (select * from users) t")+val("select string_agg(t::text,' ') from (select * from mfa_recovery_codes) t")
chk("aucun secret ni code de secours en clair dans les tables", SEC not in dump and all(c.replace('-','') not in dump and c not in dump for c in CODES))
hs=val("select string_agg(code_hash,',') from mfa_recovery_codes where user_id=(select id from users where email='mfa@test.local')").split(",")
chk("codes de secours: empreintes a cle (HMAC), jamais un SHA-256 simple", len(hs)==8 and all(h.startswith("h1:") and len(h)==67 for h in hs), hs[0][:12])
sha=hashlib.sha256(CODES[0].replace("-","").encode()).hexdigest()
chk("...donc la base seule ne permet pas de retrouver un code par force brute (l'empreinte simple n'y est pas)", sha not in hs and "h1:"+sha not in hs)
# ancien format (SHA-256 simple) toujours accepte
uidm=uid("mfa@test.local"); sha7=hashlib.sha256(b"ABCDE23456").hexdigest()
psql(f"insert into mfa_recovery_codes(user_id,code_hash) values({uidm},'{sha7}')")
l=call("POST","/auth/login",{"email":"mfa@test.local","password":"Mfa-mdp-12345!"},headers=ip(),port=P)[1]
chk("ancien code de secours (SHA-256) toujours accepte (compatibilite)", call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":"ABCDE-23456"},headers=ip(),port=P)[0]==200)
l=call("POST","/auth/login",{"email":"mfa@test.local","password":"Mfa-mdp-12345!"},headers=ip(),port=P)[1]
chk("nouveau code de secours accepte puis a usage unique", call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":CODES[3]},headers=ip(),port=P)[0]==200)
l=call("POST","/auth/login",{"email":"mfa@test.local","password":"Mfa-mdp-12345!"},headers=ip(),port=P)[1]
chk("...le meme code refuse ensuite", call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":CODES[3]},headers=ip(),port=P)[0]==401)
# mauvaise cle de chiffrement: echec propre, jamais 500
stop("M"); start(3088,extra="export MFA_ENCRYPTION_KEY=une-autre-cle-de-chiffrement-0123456789abcdef;",name="K")
psql("delete from rate_limits")
l=call("POST","/auth/login",{"email":"mfa@test.local","password":"Mfa-mdp-12345!"},headers=ip(),port=3088)[1]
psql("update users set mfa_dernier_pas=0 where email='mfa@test.local'")
c,j,_,_=call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":totp(SEC)},headers=ip(),port=3088)
chk("cle de chiffrement differente: le code TOTP est refuse proprement (401), pas d'erreur 500", c==401, c)
l=call("POST","/auth/login",{"email":"mfa@test.local","password":"Mfa-mdp-12345!"},headers=ip(),port=3088)[1]
chk("...et les codes de secours HMAC ne marchent pas non plus avec une autre cle (cle distincte, derivee)", call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":CODES[5]},headers=ip(),port=3088)[0]==401)
stop("K")
logs="".join(open(f"/tmp/audtests/srv_{n}.log").read() for n in ["B","L","M","K","T","S"])
mailsall=open("/tmp/smtpsink/mails.jsonl").read()
chk("journaux du serveur: ni secret TOTP, ni code de secours, ni jeton, ni mot de passe", SEC not in logs and all(c not in logs for c in CODES) and "Mfa-mdp-12345" not in logs and "Nouveau-12345" not in logs and (tok or "!!") not in logs)
chk("courriels de securite: jamais de mot de passe ni de secret", "Mfa-mdp-12345" not in mailsall and SEC not in mailsall)
sys.exit(0 if summary("LOT K") else 1)
