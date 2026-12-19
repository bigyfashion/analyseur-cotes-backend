# Phase 3, lot J: retour arriere vers 26.4.0 sur une base migree par 26.5.0 (2e facteur et suspension respectes, donnees intactes, aller-retour).
exec(open('/tmp/audtests/lib3.py').read())
sh("pkill -f 'node server.js'"); time.sleep(1); clear_mail(); newdb("p3")
sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345'",cwd=APP)
start(3081,name="N"); P=3081
mk=lambda e: call("POST","/auth/register",{"email":e,"password":"Matrice-12345!"},headers=ip(),port=P)[1]
ua=mk("actif@test.local"); us=mk("suspendu@test.local")
adm=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=P)[1]
cs=call("POST","/auth/mfa/setup",token=adm["accessToken"],port=P)[1]; SEC=cs["secret"]
def fresh_code(sec):
    c=totp(sec)
    while c==LAST[0]:
        time.sleep(2); c=totp(sec)
    LAST[0]=c; return c
LAST=[None]
act=call("POST","/auth/mfa/activate",{"code":totp(SEC)},token=adm["accessToken"],headers=ip(),port=P)[1]; TA=act["accessToken"]; LAST[0]=totp(SEC)
call("PUT",f"/admin/users/{us['user']['id']}/status",{"statut":"suspendu"},token=TA,port=P)
fut=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()+86400))
cid=call("POST","/coupons",{"palierCote":5,"coteCombinee":5.5,"probabiliteCombinee":0.2,"selections":[{"match":"A vs B","cote":2.3}],"premierCoupEnvoi":fut},token=TA,port=P)[1]["coupon"]["id"]
call("POST","/coupons/result",{"couponId":cid,"gagne":True},token=TA,port=P)
F=lambda: val("select count(*)||':'||md5(string_agg(id::text||email||role||statut_compte,',' order by id)) from users")+"|"+val("select count(*)||':'||md5(string_agg(id::text||selections_json,',' order by id)) from coupons")
avant=F(); stop("N")
APP_NEW=APP
APP="/tmp/old2640"; start(3082,name="O"); P=3082
chk("26.4.0 sur la base migree par 26.5.0: demarrage et lecture de la sante", call("GET","/health",port=P)[1].get("version")=="26.4.0", call("GET","/health",port=P)[1].get("version"))
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=P)
chk("26.4.0: l'administrateur avec 2e facteur doit toujours donner son code (mot de passe seul insuffisant)", c==200 and "mfaToken" in l and "accessToken" not in l, list(l)[:3])
c,v,_,_=call("POST","/auth/mfa/verify",{"mfaToken":l["mfaToken"],"code":fresh_code(SEC)},headers=ip(),port=P); TO=v.get("accessToken")
chk("26.4.0: avec le code, acces administrateur", c==200 and call("GET","/admin/users",token=TO,port=P)[0]==200)
c,_,_,_=call("POST","/auth/login",{"email":"suspendu@test.local","password":"Matrice-12345!"},headers=ip(),port=P)
chk("26.4.0: le compte suspendu reste refuse", c in (401,403), c)
chk("26.4.0: un abonne actif se connecte et lit ses donnees", call("POST","/auth/login",{"email":"actif@test.local","password":"Matrice-12345!"},headers=ip(),port=P)[0]==200)
c,perf,_,_=call("GET","/coupons/performance",token=TO,port=P); chk("26.4.0: statistiques de performance lisibles", c==200, c)
stop("O"); chk("donnees identiques apres passage sur 26.4.0", F()==avant, (avant,F()))
APP=APP_NEW; start(3083,name="N2"); P=3083
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=P)
chk("retour vers 26.5.0: tout fonctionne (2e facteur demande, donnees intactes)", c==200 and "mfaToken" in l and F()==avant)
stop("N2")
sys.exit(0 if summary("LOT J BIS (retour vers 26.4.0)") else 1)
