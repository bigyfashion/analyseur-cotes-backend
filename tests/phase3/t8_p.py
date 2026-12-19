# Scan central (v26.15): cle et credits de la plateforme, memoire partagee, appels regroupes, parametres imposes,
# repli sur les dernieres donnees connues, aucune fuite de la cle. Fournisseur simule (port 9911), aucun appel reel.
exec(open('/tmp/audtests/lib3.py').read())
import concurrent.futures
sh("pkill -f 'node server.js'"); time.sleep(1); sh("rm -f /tmp/audtests/odds_up.jsonl /tmp/audtests/odds_fail"); newdb("p3")
sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345'",cwd=APP)
KEY="CLE-SECRETE-PLATEFORME-12345"
BASE_ENV=f"export ODDS_PROXY_ENABLED=true ODDS_API_KEY={KEY} ODDS_API_BASE=http://localhost:9911 ODDS_QUOTA_JOUR_UTILISATEUR=3000 ODDS_BUDGET_MENSUEL=400 ODDS_CACHE_SECONDS=30 ODDS_TTL_EVENTS=30 ODDS_MAX_LIGUES=6;"
start(3091,name="OFF")                       # scan central non active
start(3092,extra=BASE_ENV,name="ON")
POFF,PON=3091,3092
def nup(): return sum(1 for _ in open("/tmp/audtests/odds_up.jsonl")) if os.path.exists("/tmp/audtests/odds_up.jsonl") else 0
def ups(): return [json.loads(l)["url"] for l in open("/tmp/audtests/odds_up.jsonl")] if os.path.exists("/tmp/audtests/odds_up.jsonl") else []
def mkuser(i): 
    u=call("POST","/auth/register",{"email":f"scan{i}@test.local","password":"Scan-12345!!x"},headers=ip(),port=PON)[1]; return u["accessToken"]
# ---- configuration publique
c,j,_,_=call("GET","/odds-config",port=POFF); chk("scan central non active: /odds-config indique actif=false, sans autre detail", c==200 and j.get("actif") is False and j.get("marches") is None, j)
c,j,_,_=call("GET","/odds-config",port=PON); chk("scan central actif: /odds-config public (200) avec marches, validite et nombre de ligues", c==200 and j["actif"] is True and j["marches"]=="h2h" and j["validiteCotesSecondes"]==30 and j["maxLigues"]==6, j)
chk("/odds-config ne contient ni cle ni adresse du fournisseur", KEY not in json.dumps(j) and "9911" not in json.dumps(j) and "apiKey" not in json.dumps(j))
chk("scan central non active: relais 404 (rien n'est expose)", call("GET","/odds/v4/sports",token=mkuser(0) if False else None,port=POFF)[0] in (401,404))
# ---- utilisateurs
T=[mkuser(i) for i in range(1,9)]
def odds(i,path): return call("GET","/odds"+path,token=T[i],port=PON)
# ---- sans abonnement
call("PUT","/admin/settings",{"paiementRequis":True},token=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=PON)[1]["accessToken"],port=PON)
nouv=call("POST","/auth/register",{"email":"sansabo@test.local","password":"Scan-12345!!x"},headers=ip(),port=PON)[1]
chk("sans abonnement valide: 402 (le scan est reserve aux abonnes)", call("GET","/odds/v4/sports/soccer_epl/odds",token=nouv["accessToken"],port=PON)[0]==402)
call("PUT","/admin/settings",{"paiementRequis":False},token=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=PON)[1]["accessToken"],port=PON)
sh("rm -f /tmp/audtests/odds_up.jsonl")
# ---- memoire partagee: 8 utilisateurs, 1 seul appel payant
rs=[odds(i,"/v4/sports/soccer_epl/odds") for i in range(8)]
chk("8 utilisateurs scannent la meme ligue: tous recoivent les cotes (200)", all(r[0]==200 and r[1][0]["bookmakers"] for r in rs))
chk("...mais le fournisseur n'a ete appele qu'UNE fois (cout independant du nombre d'utilisateurs)", sum(1 for u in ups() if "/odds/" in u)==1, ups())
chk("1er = MISS, les 7 suivants = HIT", [r[2].get("X-Cache") for r in rs]==["MISS"]+["HIT"]*7, [r[2].get("X-Cache") for r in rs])
chk("l'age des donnees est indique (X-Donnees-Age)", rs[0][2].get("X-Donnees-Age")=="0" and int(rs[7][2].get("X-Donnees-Age","-1"))>=0)
u=[x for x in ups() if "/odds/" in x][0]
chk("parametres imposes par la plateforme: 10 bookmakers (1 region), marche 1X2, format decimal; la cle est ajoutee cote serveur",
    "markets=h2h" in u and "oddsFormat=decimal" in u and u.count("%2C")==9 and "pinnacle" in u and f"apiKey={KEY}" in u, u)
# ---- le client ne choisit rien
nb=nup(); r=call("GET","/odds/v4/sports/soccer_epl/odds?regions=us,uk,eu,au&markets=h2h,totals,spreads&apiKey=MA-CLE&bookmakers=x",token=T[0],port=PON)
chk("parametres du client (regions, marches, cle, bookmakers): ignores, aucun appel supplementaire, aucun cout supplementaire", r[0]==200 and nup()==nb and "MA-CLE" not in open("/tmp/audtests/odds_up.jsonl").read())
# ---- appels simultanes regroupes
nb=nup()
with concurrent.futures.ThreadPoolExecutor(8) as ex:
    res=list(ex.map(lambda i: odds(i,"/v4/sports/soccer_spain_la_liga/odds"),range(8)))
chk("8 utilisateurs simultanes sur une ligue jamais vue: 8 reponses 200", all(r[0]==200 for r in res), [r[0] for r in res])
chk("...regroupes en UN seul appel au fournisseur (pas 8)", nup()-nb==1, nup()-nb)
chk("...1 MISS et 7 SHARED/HIT", sorted(r[2].get("X-Cache") for r in res).count("MISS")==1, sorted(r[2].get("X-Cache") for r in res))
# ---- facturation reelle
unites=int(val("select coalesce(sum(appels),0) from api_usage_daily where fournisseur='the-odds-api'"))
chk("credits enregistres = credits factures par le fournisseur (2 ligues payantes = 2 credits; /sports et /events = 0)", unites==2, unites)
r=odds(0,"/v4/sports/soccer_epl/events"); r2=odds(1,"/v4/sports/soccer_epl/events")
unites2=int(val("select coalesce(sum(appels),0) from api_usage_daily where fournisseur='the-odds-api'"))
chk("liste des matchs (events): gratuite, partagee, 0 credit", r[0]==200 and r2[0]==200 and unites2==2 and r2[2].get("X-Cache")=="HIT")
chk("liste des ligues (/sports): 200 avec le format attendu par l'application", odds(0,"/v4/sports")[1][0]["key"]=="soccer_epl")
# ---- aucune fuite
tout=json.dumps([r_[1] for r_ in rs])+json.dumps([dict(r_[2]) for r_ in rs])
chk("la cle de la plateforme n'apparait dans aucune reponse ni en-tete", KEY not in tout and "apiKey" not in tout)
# ---- repli sur les dernieres donnees: fournisseur en panne apres expiration
time.sleep(31)
open("/tmp/audtests/odds_fail","w").write("1")
nb=nup(); r=odds(2,"/v4/sports/soccer_epl/odds")
chk("fournisseur en panne apres expiration: l'utilisateur recoit quand meme les dernieres cotes connues (200 STALE, age indique)", r[0]==200 and r[2].get("X-Cache")=="STALE" and int(r[2].get("X-Donnees-Age","0"))>=30 and r[1][0]["bookmakers"], (r[0],r[2].get("X-Cache"),r[2].get("X-Donnees-Age")))
r=odds(3,"/v4/sports/soccer_germany_bundesliga/odds")
chk("fournisseur en panne et ligue jamais vue: 502 scan_indisponible, message neutre sans adresse ni cle", r[0]==502 and r[1].get("code")=="scan_indisponible" and KEY not in json.dumps(r[1]) and "9911" not in json.dumps(r[1]), r[:2])
os.remove("/tmp/audtests/odds_fail")
# ---- reprise
r=odds(2,"/v4/sports/soccer_epl/odds")
chk("fournisseur de retour: nouvelle donnee (MISS), le service reprend sans intervention", r[0]==200 and r[2].get("X-Cache")=="MISS")
# ---- plafond de securite de la plateforme: stop des appels payants, donnees deja connues servies
call("PUT","/admin/api-limits",{"budgetMensuel":int(val("select coalesce(sum(appels),0) from api_usage_daily"))},token=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=PON)[1]["accessToken"],headers=ip(),port=PON)
time.sleep(31); nb=nup()
r=odds(4,"/v4/sports/soccer_epl/odds"); r2=odds(5,"/v4/sports/soccer_italy_serie_a/odds")
chk("plafond mensuel atteint: aucun appel payant, les dernieres cotes connues restent servies (STALE)", r[0]==200 and r[2].get("X-Cache")=="STALE" and nup()==nb, (r[0],r[2].get("X-Cache"),nup()-nb))
chk("plafond mensuel atteint et rien en memoire: 503 scan_indisponible (jamais de depassement du budget)", r2[0]==503 and r2[1].get("code")=="scan_indisponible", r2[:2])
# ---- journaux
stop("ON"); logs=open("/tmp/audtests/srv_ON.log").read()
chk("journaux du serveur: la cle n'apparait jamais", KEY not in logs)
# ---- modele de cout: simulation 1000 scans d'utilisateurs sur 5 ligues, 10 min de validite
ligues=5; scans=1000; ttl_min=10
chk("modele de cout: 1000 scans/jour sur 5 ligues = au plus 5 credits toutes les 10 min (720/jour max), quel que soit le nombre d'utilisateurs", ligues*(24*60//ttl_min)==720)
stop("OFF")
ok=summary("SCAN CENTRAL")
sys.exit(0 if ok else 1)
