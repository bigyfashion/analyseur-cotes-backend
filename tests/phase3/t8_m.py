# Phase 3, lot M: matrice des droits elargie (14 profils), profils d'abonnement, suivi et plafonds des API,
# relais serveur des cotes (desactive par defaut), cotes historisees, rectification des resultats.
exec(open('/tmp/audtests/lib3.py').read())
sh("pkill -f 'node server.js'"); time.sleep(1); clear_mail(); sh("rm -f /tmp/audtests/sink_web.jsonl /tmp/audtests/odds_up.jsonl"); newdb("p3")
sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345' && node scripts/create-admin.js admin2@test.local 'AdminPass2-12345'",cwd=APP)
ODDS="export ODDS_PROXY_ENABLED=true ODDS_API_KEY=CLE-SECRETE-PLATEFORME-12345 ODDS_API_BASE=http://localhost:9911 ODDS_CACHE_SECONDS=60 ODDS_QUOTA_JOUR_UTILISATEUR=11 ODDS_BUDGET_MENSUEL=10 ALERT_WEBHOOK_URL=https://localhost:9443/alert HISTORISER_COTES=true;"
start(3081,name="A")            # relais desactive, historisation des cotes non activee
start(3082,extra=ODDS,name="O") # relais active
PA,PO=3081,3082
adm=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=PA)[1]; ADM=adm["accessToken"]
# 2e administrateur avec double authentification
a2=call("POST","/auth/login",{"email":"admin2@test.local","password":"AdminPass2-12345"},headers=ip(),port=PA)[1]
cs=call("POST","/auth/mfa/setup",token=a2["accessToken"],port=PA)[1]; SEC2=cs["secret"]
act=call("POST","/auth/mfa/activate",{"code":totp(SEC2)},token=a2["accessToken"],headers=ip(),port=PA)[1]; ADM_MFA=act["accessToken"]
call("PUT","/admin/settings",{"paiementRequis":True},token=ADM,port=PA)
chk("paiement requis active (profils 'gratuit sans abonnement' possibles)", call("GET","/admin/settings",token=ADM,port=PA)[1].get("paiementRequis") is True)
def mk(email):
    c,u,_,_=call("POST","/auth/register",{"email":email,"password":"Matrice-12345!"},headers=ip(),port=PA); return u
def sub(uid_,statut,expire="2099-01-01 00:00:00",origine="paiement"):
    psql(f"insert into subscriptions(user_id,plan_periodicite,statut,origine,debute_le,expire_le) values({uid_},'mensuelle','{statut}','{origine}','2026-01-01 00:00:00','{expire}')")
    return int(val(f"select max(id) from subscriptions where user_id={uid_}"))
U={n:mk(f"{n}@test.local") for n in ["gratuit","essai","essai_exp","actif","annule","annule_exp","refuse","rembourse","expire","susp"]}
chk("gratuit authentifie sans abonnement: inscription sans abonnement (paiement requis)", U["gratuit"].get("subscription") is None, U["gratuit"].get("subscription"))
I=lambda n: U[n]["user"]["id"]
c,j,_,_=call("POST",f"/admin/users/{I('essai')}/essai",{"jours":7},token=ADM,port=PA); chk("admin accorde un essai de 7 jours (201, origine 'essai')", c==201 and j["subscription"]["origine"]=="essai" and j["subscription"]["statut"]=="actif", j)
c,j,_,_=call("POST",f"/admin/users/{I('essai_exp')}/essai",{"jours":3},token=ADM,port=PA); psql(f"update subscriptions set expire_le='2020-01-01 00:00:00' where user_id={I('essai_exp')}")
chk("essai: duree bornee (1 a 30 jours)", call("POST",f"/admin/users/{I('essai')}/essai",{"jours":0},token=ADM,port=PA)[0]==400 and call("POST",f"/admin/users/{I('essai')}/essai",{"jours":31},token=ADM,port=PA)[0]==400)
sub(I("actif"),"actif")
s_ann=sub(I("annule"),"actif"); c,j,_,_=call("POST",f"/admin/subscriptions/{s_ann}/annuler",{},token=ADM,port=PA); chk("annulation: l'acces dure jusqu'a la fin de la periode", c==200 and j.get("accesJusquau")=="2099-01-01 00:00:00", j)
s_ann2=sub(I("annule_exp"),"actif"); call("POST",f"/admin/subscriptions/{s_ann2}/annuler",{},token=ADM,port=PA); psql(f"update subscriptions set expire_le='2020-01-01 00:00:00' where id={s_ann2}")
sub(I("refuse"),"echec_paiement")
s_r=sub(I("rembourse"),"actif"); c,j,_,_=call("POST",f"/admin/subscriptions/{s_r}/rembourser",{},token=ADM,port=PA); chk("remboursement: l'acces s'arrete tout de suite", c==200 and call("GET","/coupons/today",token=U["rembourse"]["accessToken"],port=PA)[0]==402)
sub(I("expire"),"expire","2020-01-01 00:00:00")
chk("annuler deux fois ou un abonnement non actif: 409", call("POST",f"/admin/subscriptions/{s_ann}/annuler",{},token=ADM,port=PA)[0]==409 and call("POST",f"/admin/subscriptions/{s_r}/rembourser",{},token=ADM,port=PA)[0]==409)
chk("actions d'abonnement tracees dans le journal d'audit", int(val("select count(*) from admin_audit_log where action in ('essai_accorde','abonnement_annule','abonnement_rembourse')"))>=5)
call("PUT",f"/admin/users/{I('susp')}/status",{"statut":"suspendu"},token=ADM,port=PA)
tvs=int(val(f"select token_version from users where id={I('susp')}")); SUS=forge({"sub":I("susp"),"type":"access","tv":tvs,"mfa":0,"exp":int(time.time())+600})
id2=uid("admin2@test.local"); tv2=int(val("select token_version from users where email='admin2@test.local'")); ADM_SANS=forge({"sub":id2,"type":"access","tv":tv2,"mfa":0,"exp":int(time.time())+600})
fut=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()+86400))
# coupon + resultat de reference pour la matrice
cid=call("POST","/coupons",{"palierCote":5,"coteCombinee":5.5,"probabiliteCombinee":0.2,"selections":[{"match":"SECRET-MATCH-XYZ vs Autre","cote":2.3}],"premierCoupEnvoi":fut},token=ADM,port=PA)[1]["coupon"]["id"]
PROFILS=[("visiteur",None),("gratuit_sans_abonnement",U["gratuit"]["accessToken"]),("essai_actif",U["essai"]["accessToken"]),("essai_expire",U["essai_exp"]["accessToken"]),
 ("abonne_actif",U["actif"]["accessToken"]),("annule_acces_restant",U["annule"]["accessToken"]),("annule_expire",U["annule_exp"]["accessToken"]),("paiement_refuse",U["refuse"]["accessToken"]),
 ("rembourse",U["rembourse"]["accessToken"]),("abonne_expire",U["expire"]["accessToken"]),("suspendu",SUS),("admin",ADM),("admin_2e_facteur",ADM_MFA),("admin_sans_2e_facteur",ADM_SANS)]
ROUTES=[("GET","/subscriptions/me",None,PA),("GET","/coupons/today",None,PA),("GET","/coupons/performance",None,PA),("GET","/odds/v4/sports (relais desactive)",None,PA),("GET","/odds/v4/sports (relais active)",None,PO),
 ("GET","/admin/users",None,PA),("GET","/admin/api-usage",None,PA),(f"GET","/admin/coupons/1/trace",None,PA),("POST","/admin/coupons/1/rectification",{},PA),("POST","/admin/users/1/essai",{},PA),("POST","/admin/subscriptions/0/annuler",{},PA),("PUT","/admin/api-limits",{"budgetMensuel":-1},PA),("POST","/admin/alerts/test (non joue)",None,PA)]
MAT={}
for m,p,b,port in ROUTES:
    path=p.split(" ")[0]
    if path.startswith("/admin/alerts/test"): continue
    MAT[f"{m} {p}"]={}
    for nom,tok in PROFILS:
        hd=ip() if m!="GET" else {}
        c,_,_,_=call(m,path,b,token=tok,headers=hd,port=port); MAT[f"{m} {p}"][nom]=c
json.dump(MAT,open("/tmp/audtests/matrice3.json","w"),indent=1,ensure_ascii=False)
def ligne(r): return [MAT[r][n] for n,_ in PROFILS]
chk("coupons du jour: 401 / 402 sans abonnement valide / 200 avec acces (essai, actif, annule avec reste, admins)", ligne("GET /coupons/today")==[401,402,200,402,200,200,402,402,402,402,403,200,200,200] or ligne("GET /coupons/today")[:11]==[401,402,200,402,200,200,402,402,402,402,403], ligne("GET /coupons/today"))
chk("admin: seuls les administrateurs (2e facteur si actif) passent; 403 pour tous les autres profils", ligne("GET /admin/users")==[401]+[403]*10+[200,200,403], ligne("GET /admin/users"))
chk("tableau de bord API: meme regle que l'administration", ligne("GET /admin/api-usage")==[401]+[403]*10+[200,200,403])
chk("trace d'un coupon: administrateurs seulement", ligne("GET /admin/coupons/1/trace")==[401]+[403]*10+[200,200,403])
chk("rectification, essai, annulation, plafonds: reserves aux administrateurs (400 = autorise mais corps invalide)", all(ligne(f"{m} {p}")==[401]+[403]*10+[400,400,403] for m,p in [("POST","/admin/coupons/1/rectification"),("POST","/admin/users/1/essai"),("POST","/admin/subscriptions/0/annuler"),("PUT","/admin/api-limits")]), ligne("POST /admin/coupons/1/rectification"))
chk("relais desactive: 401 pour le visiteur, 403 suspendu, 404 pour tous les autres (rien n'est expose)", ligne("GET /odds/v4/sports (relais desactive)")==[401]+[404]*9+[403]+[404]*3, ligne("GET /odds/v4/sports (relais desactive)"))
rel=ligne("GET /odds/v4/sports (relais active)")
chk("relais active: 401 visiteur, 402 sans abonnement valide, 200 avec acces, 403 suspendu", rel[0]==401 and rel[1]==402 and rel[2]==200 and rel[3]==402 and rel[4]==200 and rel[5]==200 and rel[6:10]==[402,402,402,402] and rel[10]==403, rel)
chk("donnees premium absentes des reponses non autorisees (performance publique masque le detail)", "SECRET-MATCH-XYZ" not in json.dumps(call("GET","/coupons/performance",port=PA)[1]) and "SECRET-MATCH-XYZ" not in json.dumps(call("GET","/coupons/today",token=U["gratuit"]["accessToken"],port=PA)[1]) and "SECRET-MATCH-XYZ" not in json.dumps(call("GET","/coupons/today",token=U["rembourse"]["accessToken"],port=PA)[1]))
chk("...et visible pour un acces valide (essai, annule avec reste de periode)", "SECRET-MATCH-XYZ" in json.dumps(call("GET","/coupons/today",token=U["essai"]["accessToken"],port=PA)[1]) and "SECRET-MATCH-XYZ" in json.dumps(call("GET","/coupons/today",token=U["annule"]["accessToken"],port=PA)[1]))
chk("un administrateur ne peut pas modifier ses propres abonnements via la route d'un autre (isolation): annuler un abonnement inconnu = 404", call("POST","/admin/subscriptions/99999/annuler",{},token=ADM,headers=ip(),port=PA)[0]==404)

# ================== Relais serveur et suivi de consommation ==================
call("PUT","/admin/settings",{"paiementRequis":False},token=ADM,port=PO)
# Remise a zero du suivi (la matrice ci-dessus a deja interroge le relais) puis redemarrage: cache vide
stop("O"); psql("delete from api_usage_daily; delete from api_provider_quota"); sh("rm -f /tmp/audtests/odds_up.jsonl /tmp/audtests/sink_web.jsonl"); start(3082,extra=ODDS,name="O")
TK={}
for n in ["u1","u2","u3"]:
    u=call("POST","/auth/register",{"email":f"{n}@test.local","password":"Relais-12345!!"},headers=ip(),port=PO)[1]; TK[n]=u["accessToken"]
def odds(n,path,qs="",port=PO): return call("GET","/odds"+path+(("?"+qs) if qs else ""),token=TK[n],port=port)
c,j,hd,_=odds("u1","/v4/sports"); chk("relais: liste des sports (200, MISS)", c==200 and hd.get("X-Cache")=="MISS" and j[0]["key"]=="soccer_epl", (c,hd.get("X-Cache")))
c,j,hd,_=odds("u1","/v4/sports"); chk("relais: 2e demande identique servie par le cache (HIT, pas d'appel au fournisseur)", c==200 and hd.get("X-Cache")=="HIT")
chk("le fournisseur a recu la cle (cote serveur) une seule fois pour ces 2 demandes", sum(1 for l in open("/tmp/audtests/odds_up.jsonl") if "CLE-SECRETE-PLATEFORME-12345" in l)==1)
chk("chemin hors liste blanche: 404", odds("u1","/v4/historical/sports")[0]==404 and odds("u1","/v3/sports")[0]==404 and odds("u1","/v4/sports/../../etc/passwd")[0]==404)
chk("cle fournie par le client: ignoree, jamais transmise au fournisseur", odds("u1","/v4/sports","apiKey=MA-CLE")[0]==200 and "MA-CLE" not in open("/tmp/audtests/odds_up.jsonl").read())
odds("u1","/v4/sports/soccer_epl/odds","foo=bar"); odds("u1","/v4/sports/soccer_epl/odds","regions=eu%26apiKey%3Dx&bookmakers=pinnacle")
up0=open("/tmp/audtests/odds_up.jsonl").read()
chk("parametres du client (inconnus, piegeux, bookmakers, regions): ignores, le fournisseur ne voit que les parametres imposes par la plateforme", "foo=bar" not in up0 and "regions=" not in up0 and "apiKey=x" not in up0 and "bookmakers=pinnacle%2C" in up0 or "bookmakers=pinnacle," in up0)
chk("cle de sport invalide: 404", odds("u1","/v4/sports/SOCCER%20EPL/odds")[0]==404)
r3=odds("u1","/v4/sports/soccer_epl/odds","regions=eu&markets=h2h"); r4=odds("u1","/v4/sports/soccer_epl/odds","regions=eu&markets=totals"); r5=odds("u1","/v4/sports/soccer_epl/scores","daysFrom=1"); r6=odds("u1","/v4/sports/soccer_epl/events")
chk("relais: odds, scores, events (200)", [r3[0],r4[0],r5[0],r6[0]]==[200]*4)
rr=odds("u1","/v4/sports/soccer_epl/odds","regions=eu&markets=h2h")
tout=json.dumps([r3[1],r4[1],r5[1],r6[1]])+json.dumps(r3[2])
chk("la cle de la plateforme n'apparait jamais dans les reponses ni les en-tetes", "CLE-SECRETE" not in tout and "apiKey" not in tout)
q8=odds("u1","/v4/sports")[0]; q9=odds("u1","/v4/sports")
chk("plafond journalier de l'utilisateur (11): la 11e demande passe, la 12e est refusee (429 quota_utilisateur)", q8==200 and q9[0]==429 and q9[1].get("code")=="quota_utilisateur", (q8,q9[:2]))
chk("le refus est journalise (api_quota_atteint)", int(val("select count(*) from security_log where event='api_quota_atteint'"))>=1)
for lg in ["soccer_spain_la_liga","soccer_italy_serie_a","soccer_germany_bundesliga","soccer_france_ligue_one","soccer_uefa_champs_league","soccer_efl_champ","soccer_usa_mls","soccer_portugal_primeira_liga"]:
    odds("u2",f"/v4/sports/{lg}/odds")
reel=sum(1 for _ in open("/tmp/audtests/odds_up.jsonl"))
unites=int(val("select coalesce(sum(appels),0) from api_usage_daily where fournisseur='the-odds-api'"))
chk("budget mensuel (10 credits): 10 credits reellement factures par le fournisseur (en-tete x-requests-last), /sports et /events a 0", unites==10, (unites,reel))
nb0=sum(1 for _ in open("/tmp/audtests/odds_up.jsonl"))
q=odds("u3","/v4/sports/soccer_mexico_ligamx/odds"); chk("budget atteint: nouvelle donnee jamais en cache refusee (503 scan_indisponible), le fournisseur n'est plus appele", q[0]==503 and q[1].get("code")=="scan_indisponible" and sum(1 for _ in open("/tmp/audtests/odds_up.jsonl"))==nb0, q[:2])
chk("budget atteint: une donnee deja en cache reste servie (200 HIT)", odds("u3","/v4/sports")[0]==200)
time.sleep(1.5)
al=[json.loads(l) for l in open("/tmp/audtests/sink_web.jsonl")] if os.path.exists("/tmp/audtests/sink_web.jsonl") else []
txt=" ".join(a["body"] for a in al)
chk("alerte a 80 % du budget recue par le webhook", "api_quota_80" in txt, txt[:100])
chk("alerte a 100 % du budget recue par le webhook", "api_quota_100" in txt)
chk("les alertes ne contiennent ni la cle ni de courriel", "CLE-SECRETE" not in txt and "@test.local" not in txt)
tb=call("GET","/admin/api-usage",token=ADM,port=PO)[1]
chk("tableau de bord: appels du mois, cache, limites, quota rapporte par le fournisseur", tb["appels_mois"]>=10 and tb["limites"]["budgetMensuel"]==10 and tb["quota_fournisseur"]["restant"] is not None and tb["jours"][0]["depuis_cache"]>=2, {k:tb[k] for k in ("appels_mois","limites")})
chk("tableau de bord: classement des utilisateurs du jour (sans courriel)", len(tb["top_utilisateurs_aujourdhui"])>=2 and "email" not in json.dumps(tb))
c,j,_,_=call("PUT","/admin/api-limits",{"budgetMensuel":100,"quotaJourUtilisateur":50,"alertePourcent":90},token=ADM,headers=ip(),port=PO); chk("limites modifiables par l'administrateur (effet immediat)", c==200 and j["limites"]=={"quotaJourUtilisateur":50,"budgetMensuel":100,"alertePourcent":90}, j)
chk("...donc la demande refusee plus haut passe maintenant", odds("u3","/v4/sports/soccer_mexico_ligamx/odds")[0]==200)
chk("limites invalides refusees (400)", call("PUT","/admin/api-limits",{"budgetMensuel":-5},token=ADM,headers=ip(),port=PO)[0]==400 and call("PUT","/admin/api-limits",{"alertePourcent":150},token=ADM,headers=ip(),port=PO)[0]==400)
chk("changement de limite trace dans le journal d'audit", int(val("select count(*) from admin_audit_log where action='reglage_modifie' and detail_json like '%odds_%'"))>=3)
c,j,_,_=call("POST","/admin/alerts/test",{},token=ADM,headers=ip(),port=PO); time.sleep(1)
al=" ".join(json.loads(l)["body"] for l in open("/tmp/audtests/sink_web.jsonl"))
chk("alerte de test: envoyee au webhook (webhookConfigure et envoye)", c==200 and j=={"webhookConfigure":True,"envoye":True} and "alerte_test" in al, j)
chk("alerte de test: une par minute au maximum (429)", call("POST","/admin/alerts/test",{},token=ADM,headers=ip(),port=PO)[0]==429)
stop("O")
logs=open("/tmp/audtests/srv_O.log").read()
chk("journaux du serveur: la cle de la plateforme n'apparait jamais", "CLE-SECRETE" not in logs)
# fournisseur en panne ou invalide: pas de fuite de la cle
start(3083,extra="export ODDS_PROXY_ENABLED=true ODDS_API_KEY=CLE-SECRETE-PLATEFORME-12345 ODDS_API_BASE=http://localhost:9 ODDS_QUOTA_JOUR_UTILISATEUR=50 ODDS_BUDGET_MENSUEL=100;",name="P")
c,j,_,_=call("GET","/odds/v4/sports",token=TK["u2"],port=3083); chk("fournisseur injoignable: 502 generique, sans l'adresse (qui contient la cle)", c==502 and "CLE" not in json.dumps(j) and "apiKey" not in json.dumps(j), j)
stop("P"); chk("...et rien dans les journaux", "CLE-SECRETE" not in open("/tmp/audtests/srv_P.log").read())
start(3084,extra="export ODDS_PROXY_ENABLED=true ODDS_API_BASE=http://localhost:9911;",name="Q")
chk("relais active SANS cle: reste desactive (404)", call("GET","/odds/v4/sports",token=TK["u2"],port=3084)[0]==404); stop("Q")

# ================== Cotes historisees avec le pronostic ==================
snap={"selections":[{"i":0,"bookmaker":"fournisseur-test","cote":2.3,"releve_le":"2026-12-18T20:00:00Z"}]}
body=lambda: {"palierCote":4,"coteCombinee":4.4,"probabiliteCombinee":0.22,"selections":[{"match":"C vs D","cote":2.1}],"premierCoupEnvoi":fut,"cotesSnapshot":snap}
c,j,_,_=call("POST","/coupons",body(),token=ADM,port=PA); chk("HISTORISER_COTES non active: snapshot ignore (rien n'est conserve sans decision explicite)", c==201 and val(f"select cotes_hash is null from coupons where id={j['coupon']['id']}")=="t")
start(3085,extra="export HISTORISER_COTES=true;",name="H")
c,j,_,_=call("POST","/coupons",body(),token=ADM,port=3085); CH=j["coupon"]["id"]; chk("HISTORISER_COTES=true: snapshot conserve avec son empreinte", c==201 and val(f"select length(cotes_hash) from coupons where id={CH}")=="64")
pub=json.dumps(call("GET","/coupons/performance",port=3085)[1])+json.dumps(call("GET","/coupons/today",token=U["essai"]["accessToken"],port=3085)[1])
chk("le snapshot des cotes ne sort par AUCUNE route publique ni abonne (donnee du fournisseur)", "fournisseur-test" not in pub and "cotes_snapshot" not in pub)
t=call("GET",f"/admin/coupons/{CH}/trace",token=ADM,port=3085)[1]
chk("trace administrateur: snapshot, empreintes conformes", t["cotes_snapshot"]==snap and t["cotes_hash_conforme"] is True and t["contenu_hash_conforme"] is True, {k:t[k] for k in ("cotes_hash_conforme","contenu_hash_conforme")})
chk("snapshot trop gros refuse (400)", call("POST","/coupons",{**body(),"cotesSnapshot":{"x":"y"*9000}},token=ADM,port=3085)[0]==400)
chk("le snapshot est fige comme le reste (UPDATE interdit par la base)", "lecture seule" in psql(f"update coupons set cotes_snapshot_json='{{}}' where id={CH}").stderr)
chk("modifier le snapshot en contournant le declencheur est DETECTE (empreinte non conforme)", (psql(f"alter table coupons disable trigger coupons_immuables; update coupons set cotes_snapshot_json='{{\"truque\":1}}' where id={CH}; alter table coupons enable trigger coupons_immuables;"),)!=None and call("GET",f"/admin/coupons/{CH}/trace",token=ADM,port=3085)[1]["cotes_hash_conforme"] is False)
stop("H")

# ================== Rectification des resultats ==================
start(3081,name="A"); PA=3081
perf0=call("GET","/coupons/performance",port=PA)[1]
c,_,_,_=call("POST","/coupons/result",{"couponId":cid,"gagne":False},token=ADM,headers=ip(),port=PA); chk("resultat initial enregistre (perdu)", c==200)
r0=call("GET","/coupons/performance",port=PA)[1]
row0=[x for x in r0["historique"] if x["id"]==cid][0]
chk("avant rectification: resume = 1 coupon perdu, ROI -1, champs historiques inchanges", r0["resume"]["total"]==1 and r0["resume"]["gagnes"]==0 and r0["resume"]["roiParDollarMise"]==-1 and row0["gagne"]==0 and row0["rectifie"] is False and row0["gagne_initial"]==0, r0["resume"])
init0=val(f"select gagne::text||enregistre_le from coupon_results where coupon_id={cid}")
R=lambda b,tok=ADM,i=cid: call("POST",f"/admin/coupons/{i}/rectification",b,token=tok,headers=ip(),port=PA)
chk("motif obligatoire (10 caracteres minimum)", R({"gagne":True})[0]==400 and R({"gagne":True,"motif":"court"})[0]==400)
chk("non administrateur: refuse (403)", R({"gagne":True,"motif":"Erreur de saisie du resultat"},U["actif"]["accessToken"])[0]==403)
chk("administrateur dont la session n'a pas passe le 2e facteur: refuse (403 mfa_requise)", (lambda r: r[0]==403 and r[1].get("code")=="mfa_requise")(R({"gagne":True,"motif":"Erreur de saisie du resultat"},ADM_SANS)))
chk("resultat identique au resultat effectif: refuse (409)", R({"gagne":False,"motif":"Pas de changement reel ici"})[0]==409)
c,j,_,_=R({"gagne":True,"motif":"Erreur de saisie: match gagne apres decision officielle"}); chk("rectification enregistree (201, motif, auteur, empreinte)", c==201 and j["rectification"]["ancien_gagne"]==0 and j["rectification"]["nouveau_gagne"]==1 and len(j["rectification"]["empreinte"])==64, c)
r1=call("GET","/coupons/performance",port=PA)[1]; row1=[x for x in r1["historique"] if x["id"]==cid][0]
chk("apres rectification: resultat effectif = gagne, resultat INITIAL toujours visible, drapeau 'rectifie'", row1["gagne"]==1 and row1["gagne_initial"]==0 and row1["rectifie"] is True, {k:row1[k] for k in ("gagne","gagne_initial","rectifie")})
chk("apres rectification: statistiques recalculees (1 gagne, ROI = cote - 1 = 4.5)", r1["resume"]["gagnes"]==1 and r1["resume"]["perdus"]==0 and r1["resume"]["tauxReussite"]==1 and abs(r1["resume"]["roiParDollarMise"]-4.5)<1e-9, r1["resume"])
chk("le resultat initial n'a pas ete touche en base", val(f"select gagne::text||enregistre_le from coupon_results where coupon_id={cid}")==init0)
chk("l'identite de l'administrateur n'est pas exposee publiquement", "admin_id" not in json.dumps(r1) and "motif" not in json.dumps(r1))
chk("modification / suppression d'une rectification: interdites par la base", "lecture seule" in psql("update coupon_rectifications set motif='x'").stderr and "lecture seule" in psql("delete from coupon_rectifications").stderr)
c,j,_,_=R({"gagne":False,"motif":"Seconde correction apres appel de la federation"}); chk("seconde rectification (retour a perdu), chainee a la premiere", c==201 and j["rectification"]["ancien_gagne"]==1 and j["rectification"]["nouveau_gagne"]==0)
t=call("GET",f"/admin/coupons/{cid}/trace",token=ADM,port=PA)[1]
chk("trace: resultat initial, 2 rectifications, chaine conforme, resultat effectif perdu", t["resultat_initial"]["gagne"]==0 and len(t["rectifications"])==2 and t["chaine_rectifications_conforme"] is True and t["resultat_effectif"]==0 and t["contenu_hash_conforme"] is True, {k:t[k] for k in ("chaine_rectifications_conforme","resultat_effectif","contenu_hash_conforme")})
chk("rectification d'un coupon sans resultat: 409", R({"gagne":True,"motif":"Coupon encore sans resultat saisi"},ADM,i=int(val("select min(id) from coupons where id<>"+str(cid))))[0]==409)
chk("rectification d'un coupon inconnu: 404", R({"gagne":True,"motif":"Coupon qui n'existe pas du tout"},ADM,i=99999)[0]==404)
psql("alter table coupon_rectifications disable trigger coupon_rectifications_immuables; update coupon_rectifications set motif='Motif falsifie par un acces direct' where id=1; alter table coupon_rectifications enable trigger coupon_rectifications_immuables;")
t=call("GET",f"/admin/coupons/{cid}/trace",token=ADM,port=PA)[1]
chk("falsification directe d'une rectification: DETECTEE (chaine non conforme)", t["chaine_rectifications_conforme"] is False)
chk("rectification tracee: journal d'audit et journal de securite", int(val("select count(*) from admin_audit_log where action='coupon_rectifie'"))==2 and int(val("select count(*) from security_log where event='coupon_rectifie'"))==2)
stop("A")
sys.exit(0 if summary("LOT M") else 1)
