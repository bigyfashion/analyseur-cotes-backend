# Phase 3, lot N: purge a plancher de retention, journal externe protege, alertes, disponibilite, bcrypt natif vs JavaScript.
exec(open('/tmp/audtests/lib3.py').read())
sh("pkill -f 'node server.js'"); time.sleep(1); clear_mail(); sh("rm -f /tmp/audtests/sink_web.jsonl"); newdb("p3")
sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345'",cwd=APP)
WEB=lambda: [json.loads(l) for l in open("/tmp/audtests/sink_web.jsonl")] if os.path.exists("/tmp/audtests/sink_web.jsonl") else []

# ---------- Purge a plancher
def ancien(jours,event="login_echec"):
    psql(f"insert into security_log(event,ip,created_at) values('{event}','10.0.0.1',to_char((now() at time zone 'utc')-interval '{jours} days','YYYY-MM-DD HH24:MI:SS'))")
for j in (10,40,100): ancien(j)
sh(f"{ENVSH}; node db/init.js",cwd=APP)
psql("select purger_journal_securite(5)")
chk("fonction de purge: plancher de 30 jours meme si on demande 5 (la ligne de 10 jours reste, celle de 40 jours part)", val("select string_agg(((now() at time zone 'utc')::date - created_at::date)::text,',' order by id) from security_log where event='login_echec'")=="10", val("select string_agg(((now() at time zone 'utc')::date - created_at::date)::text,',') from security_log"))
ancien(40); ancien(100)
start(3081,extra="export SECURITY_LOG_RETENTION_DAYS=90;",name="A"); time.sleep(1.5)
chk("purge du serveur (retention 90 j): 100 jours supprime, 40 jours conserve", val("select count(*) from security_log where event='login_echec' and created_at < to_char((now() at time zone 'utc')-interval '90 days','YYYY-MM-DD HH24:MI:SS')")=="0" and int(val("select count(*) from security_log where event='login_echec'"))==2, val("select count(*) from security_log"))
stop("A")
# role applicatif: pas de DELETE sur le journal, mais la fonction de purge est utilisable
newdb("p4"); sh(f"export DATABASE_URL='postgres://postgres@localhost:5544/p4?host=/tmp' DATABASE_SSL=false JWT_SECRET={SECRET}; node db/init.js",cwd=APP)
subprocess.run(["su","postgres","-c","psql -h /tmp -p 5544 -d p4 -q -v DBNAME=p4 -v app_password=\"'AppPw-test-123456'\" -v migrate_password=\"'MigPw-test-123456'\" -f /home/claude/analyseur-cotes-backend/db/roles.sql"],capture_output=True)
APPQ=lambda s: subprocess.run(["bash","-c",f"PGPASSWORD=AppPw-test-123456 psql -h localhost -p 5544 -U analyseur_app -d p4 -tA -v ON_ERROR_STOP=1"],input=s,capture_output=True,text=True)
psql("insert into security_log(event,ip,created_at) values('x','1.1.1.1','2020-01-01 00:00:00')","p4")
r=APPQ("delete from security_log"); chk("role applicatif: DELETE sur le journal de securite refuse", "permission denied" in r.stderr, r.stderr.strip()[:80])
r=APPQ("update security_log set event='y'"); chk("role applicatif: UPDATE du journal refuse", "permission denied" in r.stderr)
r=APPQ("select purger_journal_securite(90)"); chk("role applicatif: la fonction de purge est utilisable (supprime l'ancien, plancher 30 j)", r.returncode==0 and r.stdout.strip()=="1" or val("select count(*) from security_log","p4")=="0", r.stdout.strip()+r.stderr.strip()[:80])
psql("insert into security_log(event,ip) values('recent','1.1.1.1')","p4")
APPQ("select purger_journal_securite(0)"); chk("...et ne supprime jamais ce qui a moins de 30 jours, meme avec 0", val("select count(*) from security_log where event='recent'","p4")=="1")
r=APPQ("delete from admin_audit_log"); chk("role applicatif: journal d'audit des administrateurs non effacable", "permission denied" in r.stderr)
r=APPQ("update coupon_rectifications set motif='x'"); chk("role applicatif: rectifications non modifiables", "permission denied" in r.stderr)
r=APPQ("alter table users add column z int"); chk("role applicatif: aucune modification de schema", "must be owner" in r.stderr or "permission denied" in r.stderr)

# ---------- Journal externe
LOG="export LOG_SINK_URL=https://localhost:9443/log LOG_SINK_TOKEN=jeton-sink-de-test LOG_SINK_HMAC_KEY=cle-hmac-de-test ENVIRONNEMENT=qa;"
start(3082,extra=LOG,name="J"); P=3082
adm=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=P)[1]; T=adm["accessToken"]
for i in range(3): call("POST","/auth/login",{"email":"inconnu@test.local","password":"Mot-de-passe-secret-xyz"},headers=ip(),port=P)
call("PUT","/admin/settings",{"paiementRequis":False},token=T,port=P)
c,j,_,_=call("GET","/admin/security-log",token=T,port=P); chk("etat de l'envoi externe visible par l'administrateur", j["journalExterne"]["actif"] is True, j["journalExterne"])
time.sleep(6.5)
w=[x for x in WEB() if x["path"]=="/log"]; ev=[e for x in w for e in json.loads(x["body"])["evenements"]]
chk("journal externe: lots recus (jeton Bearer, environnement 'qa')", len(w)>=1 and w[0]["headers"].get("authorization")=="Bearer jeton-sink-de-test" and json.loads(w[0]["body"])["environnement"]=="qa", len(w))
chk("journal externe: signature HMAC valide sur chaque lot", all(x["sigOk"] is True for x in w), [x["sigOk"] for x in w])
chk("journal externe: echecs de connexion ET actions d'administration recus", sum(1 for e in ev if e.get("event")=="login_echec")==3 and any(e.get("event")=="reglage_modifie" and e.get("niveau")=="AUDIT" for e in ev), [e.get("event") for e in ev][:8])
corps=json.dumps(ev)
chk("journal externe: ni mot de passe, ni jeton, ni courriel complet", "Mot-de-passe-secret-xyz" not in corps and "AdminPass" not in corps and "jeton-sink" not in corps and "inconnu@test.local" not in corps and T not in corps)
stop("J")
# service externe en panne
start(3083,extra="export LOG_SINK_URL=https://localhost:9443/panne;",name="JP"); P=3083
adm=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=P)[1]; T=adm["accessToken"]
t0=time.time()
for i in range(3): call("POST","/auth/login",{"email":"inconnu@test.local","password":"x"*12},headers=ip(),port=P)
chk("service de journalisation en panne: l'application repond normalement et vite", time.time()-t0<3, round(time.time()-t0,2))
time.sleep(10)
j=call("GET","/admin/security-log",token=T,port=P)[1]["journalExterne"]
chk("...les evenements perdus sont comptes (visibles dans l'etat), aucune erreur", j["perdus"]>=3 and j["en_attente"]==0, j)
stop("JP")
chk("journaux serveur sans erreur non geree", "UnhandledPromiseRejection" not in open("/tmp/audtests/srv_JP.log").read())

# ---------- Alertes
sh("rm -f /tmp/audtests/sink_web.jsonl")
script='''process.env.NODE_ENV="test";const {alerter,EVENEMENTS_ALERTE}=require("./services/alerts");(async()=>{const r={};for(const e of EVENEMENTS_ALERTE){r[e]=await alerter(e,{essai:true});}
const dup=await alerter("compte_suspendu",{essai:true}); console.log(JSON.stringify({r,dup,n:EVENEMENTS_ALERTE.size}))})()'''
out=sh(f"cd {APP}; {ENVSH}; export ALERT_WEBHOOK_URL=https://localhost:9443/alert; node -e '{script}'")
res=json.loads(out.stdout.strip().splitlines()[-1]); time.sleep(1)
recus=" ".join(x["body"] for x in WEB() if x["path"]=="/alert")
chk(f"alertes: les {res['n']} types d'evenements sont livres au webhook", all(res["r"].values()) and all(e in recus for e in res["r"]), [e for e,v in res["r"].items() if not v])
chk("alertes: anti-inondation (2e alerte du meme type dans les 5 minutes non envoyee)", res["dup"] is False)
out=sh(f"cd {APP}; {ENVSH}; export ALERT_WEBHOOK_URL=http://localhost:9443/alert; node -e '{script}'")
chk("alertes: un webhook en http (non chiffre) est refuse", not any(json.loads(out.stdout.strip().splitlines()[-1])["r"].values()))
out=sh(f"cd {APP}; {ENVSH}; export ALERT_WEBHOOK_URL=https://localhost:9443/panne; node -e '{script}'")
chk("alertes: webhook en panne => aucune exception (retourne false)", out.returncode==0 and not any(json.loads(out.stdout.strip().splitlines()[-1])["r"].values()))
# alertes declenchees par de vrais evenements
sh("rm -f /tmp/audtests/sink_web.jsonl"); start(3084,extra="export ALERT_WEBHOOK_URL=https://localhost:9443/alert;",name="AL"); P=3084
adm=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=P)[1]; T=adm["accessToken"]
for i in range(5): call("POST","/auth/login",{"email":"cible@test.local","password":"x"*12},headers=ip(),port=P)
u=call("POST","/auth/register",{"email":"role@test.local","password":"Role-mdp-12345!"},headers=ip(),port=P)[1]
call("PUT",f"/admin/users/{u['user']['id']}/role",{"role":"visiteur"},token=T,headers=ip(),port=P)
u2=call("POST","/auth/login",{"email":"role@test.local","password":"Role-mdp-12345!"},headers=ip(),port=P)[1]; UT=u2["accessToken"]
cs=call("POST","/auth/mfa/setup",token=UT,port=P)[1]; call("POST","/auth/mfa/activate",{"code":totp(cs["secret"])},token=UT,headers=ip(),port=P)
time.sleep(1.5); recus=" ".join(x["body"] for x in WEB() if x["path"]=="/alert")
chk("alerte reelle: rafale d'echecs de connexion", "rafale_echecs_connexion" in recus)
chk("alerte reelle: changement de role", "role_modifie" in recus)
chk("alerte reelle: activation du 2e facteur", "mfa_active" in recus)
stop("AL")

# ---------- Disponibilite
start(3085,name="R"); c,j,_,_=call("GET","/ready",port=3085); chk("/ready: 200 {ok:true} quand la base repond, sans aucun detail", c==200 and j=={"ok":True}, j)
stop("R")
stub='''process.env.NODE_ENV="test";const db=require("./db");db.query=()=>Promise.reject(new Error("panne base de donnees secrete"));const app=require("./server");const s=app.listen(3086,async()=>{const r=await fetch("http://localhost:3086/api/v1/ready");console.log(r.status,await r.text());s.close();process.exit(0)})'''
o=sh(f"cd {APP}; {ENVSH}; node -e '{stub}'"); chk("/ready: 503 {ok:false} quand la base est en panne, sans fuite du message d'erreur", o.stdout.strip().startswith("503") and "secrete" not in o.stdout, o.stdout.strip())

# ---------- bcrypt: JavaScript vs natif
NATIF="export NODE_PATH=/tmp/bcryptbench/node_modules BCRYPT_IMPL=native;"
start(3087,name="JS"); P=3087
u=call("POST","/auth/register",{"email":"jsuser@test.local","password":"Hash-par-JS-12345"},headers=ip(),port=P)[1]
stop("JS")
chk("hachage JavaScript: cout 12", val("select left(password_hash,7) from users where email='jsuser@test.local'") in ("$2a$12$","$2b$12$"))
start(3088,extra=NATIF,name="NAT"); P=3088
chk("serveur en mode natif: connexion avec un hachage cree par la version JavaScript", call("POST","/auth/login",{"email":"jsuser@test.local","password":"Hash-par-JS-12345"},headers=ip(),port=P)[0]==200)
call("POST","/auth/register",{"email":"natuser@test.local","password":"Hash-par-natif-12345"},headers=ip(),port=P)
chk("hachage natif: cout 12 conserve ($2b$12$)", val("select left(password_hash,7) from users where email='natuser@test.local'")=="$2b$12$")
stop("NAT"); start(3089,name="JS2"); P=3089
chk("serveur JavaScript: connexion avec un hachage cree par le module natif", call("POST","/auth/login",{"email":"natuser@test.local","password":"Hash-par-natif-12345"},headers=ip(),port=P)[0]==200)
chk("...et mauvais mot de passe toujours refuse", call("POST","/auth/login",{"email":"natuser@test.local","password":"Hash-par-natif-12346"},headers=ip(),port=P)[0]==401)
stop("JS2")
start(3090,extra="export BCRYPT_COST=8;",name="C8"); P=3090
call("POST","/auth/register",{"email":"cout8@test.local","password":"Cout-minimum-12345"},headers=ip(),port=P)
chk("BCRYPT_COST=8: ignore, le cout reste 12 (le niveau de protection n'est jamais abaisse)", val("select left(password_hash,7) from users where email='cout8@test.local'") in ("$2a$12$","$2b$12$"))
stop("C8"); chk("...avec une alerte au demarrage", "bcrypt_cout_ignore" in open("/tmp/audtests/srv_C8.log").read())
start(3091,extra="export BCRYPT_IMPL=native;",name="ABS"); stop("ABS")
chk("module natif demande mais absent: retour a bcryptjs avec alerte, sans echec de demarrage", "bcrypt_natif_absent" in open("/tmp/audtests/srv_ABS.log").read())
# Blocage de la boucle d'evenements pendant des connexions simultanees
def charge(extra,port,name):
    start(port,extra=extra,name=name)
    call("POST","/auth/register",{"email":"charge@test.local","password":"Charge-12345!!"},headers=ip(),port=port) if val("select count(*) from users where email='charge@test.local'")=="0" else None
    lat=[]; stopf=[False]
    def sonde():
        while not stopf[0]:
            t=time.time(); call("GET","/health",port=port); lat.append(time.time()-t); time.sleep(0.05)
    th=threading.Thread(target=sonde); th.start()
    tl=[threading.Thread(target=lambda: call("POST","/auth/login",{"email":"charge@test.local","password":"Charge-12345!!"},headers=ip(),port=port)) for _ in range(6)]
    t0=time.time(); [t.start() for t in tl]; [t.join() for t in tl]; dur=time.time()-t0
    stopf[0]=True; th.join(); stop(name)
    lat.sort(); return {"connexions_par_s":round(6/dur,1),"health_p50_ms":round(lat[len(lat)//2]*1000),"health_max_ms":round(lat[-1]*1000)}
rjs=charge("",3092,"LJ"); rna=charge(NATIF,3093,"LN")
json.dump({"bcryptjs":rjs,"natif":rna},open("/tmp/audtests/bench_login.json","w"),indent=1); print(rjs,rna)
chk("mesure: 6 connexions simultanees, le module natif libere la boucle d'evenements (/health plus reactif) et traite plus de connexions par seconde", rna["health_max_ms"]<rjs["health_max_ms"] and rna["connexions_par_s"]>rjs["connexions_par_s"], (rjs,rna))
sys.exit(0 if summary("LOT N") else 1)
