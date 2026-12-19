exec(open('/tmp/audtests/t5.py').read().split("# --- Preparation")[0])
sh("pkill -f 'node server.js'"); time.sleep(1)
# serveur avec le role limite et sans migration au demarrage
p=subprocess.Popen(["bash","-c",f"{ENVSH}; export DATABASE_URL='postgres://analyseur_app:AppPw-test-123456@localhost:5544/p4'; export PORT=3072 SKIP_SCHEMA_INIT=true; exec node server.js"],cwd=APP,stdout=open("/tmp/audtests/srv_roles.log","w"),stderr=subprocess.STDOUT,preexec_fn=os.setsid)
for _ in range(40):
    try: urllib.request.urlopen("http://localhost:3072/api/v1/health",timeout=1); break
    except Exception: time.sleep(0.25)
P=3072
c,u,_,_=call("POST","/auth/register",{"email":"role@test.local","password":"Role-12345!!"},headers=ip(),port=P); chk("role limite: inscription", c==201, c)
c,l,_,_=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=P); chk("role limite: login admin", c==200)
fut=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()+86400))
c,cp,_,_=call("POST","/coupons",{"palierCote":4,"coteCombinee":4.2,"probabiliteCombinee":0.24,"selections":[{"m":"x"}],"premierCoupEnvoi":fut},token=l["accessToken"],port=P); chk("role limite: publication de coupon", c==201, c)
c,_,_,_=call("POST","/coupons/result",{"couponId":cp["coupon"]["id"],"gagne":True},token=l["accessToken"],port=P); chk("role limite: resultat", c==200)
c,_,_,_=call("POST","/auth/forgot-password",{"email":"role@test.local"},headers=ip(),port=P); time.sleep(1); chk("role limite: recuperation de compte", c==200)
c,_,_,_=call("PUT",f"/admin/users/{u['user']['id']}/status",{"statut":"suspendu"},token=l["accessToken"],port=P); chk("role limite: suspension", c==200)
c,_,_,_=call("POST","/auth/refresh",{"refreshToken":l["refreshToken"]},headers=ip(),port=P); chk("role limite: renouvellement", c==200)
c,j,_,_=call("GET","/admin/security-log",token=l["accessToken"],port=P); chk("role limite: journal lisible", c==200)
log=open("/tmp/audtests/srv_roles.log").read()
d=[json.loads(x) for x in log.splitlines() if '"db_diagnostic"' in x][0]
chk("diagnostic au demarrage: compte non superutilisateur, proprietaire de 0 table", d["compte_superutilisateur"] is False and d["compte_proprietaire_des_tables"]==0, d)
chk("aucune erreur 'permission denied' dans les journaux du serveur", "permission denied" not in log, [x for x in log.splitlines() if "denied" in x][:2])
os.killpg(os.getpgid(p.pid),signal.SIGTERM)
print(f"== ROLES: {sum(RES)}/{len(RES)} ==")
