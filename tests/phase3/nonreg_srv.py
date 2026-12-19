# Lot O: non-regression des statistiques serveur. Memes coupons et memes resultats publies sur 26.3.2 et 26.5.0.
exec(open('/tmp/audtests/lib3.py').read())
sh("pkill -f 'node server.js'"); time.sleep(1)
fut=lambda h: time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()+3600*h))
import random
rng=random.Random(2026)
DATA=[]
for i in range(24):
    pal=[4,5,10,20][i%4]; cote=round(pal*(1+rng.random()*0.35),2); prob=round(1/cote*(0.8+rng.random()*0.4),4)
    sel=[{"match":f"Equipe {i}A vs Equipe {i}B","selection":"Victoire","cote":round(rng.uniform(1.2,3),2),"proba":round(rng.uniform(.3,.8),3)} for _ in range(rng.randint(2,4))]
    res=None if i%6==5 else (rng.random()<0.45)
    DATA.append((pal,cote,prob,sel,res))
def jouer(app,port,db,label):
    global APP
    APP=app; ENV=f"export P3DB={db};"
    newdb(db)
    sh(f"export P3DB={db}; {ENVSH}; node db/init.js >/dev/null; node scripts/create-admin.js admin@test.local 'AdminPass-12345'",cwd=app)
    start(port,extra=f"export DATABASE_URL='postgres://postgres@localhost:5544/{db}?host=/tmp';",name=label)
    adm=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=port)[1]; T=adm["accessToken"]
    for k,(pal,cote,prob,sel,res) in enumerate(DATA):
        r=call("POST","/coupons",{"palierCote":pal,"coteCombinee":cote,"probabiliteCombinee":prob,"selections":sel,"premierCoupEnvoi":fut(24+k)},token=T,port=port)
        cid=r[1]["coupon"]["id"]
        if res is not None: call("POST","/coupons/result",{"couponId":cid,"gagne":res},token=T,port=port)
    perf=call("GET","/coupons/performance",token=T,port=port)[1]
    hist=call("GET","/coupons/performance",port=port)
    today=call("GET","/coupons/today",token=T,port=port)
    stop(label)
    return perf,hist,today
OLD="/tmp/old2632"; NEW="/home/claude/analyseur-cotes-backend"
po,ho,to=jouer(OLD,3071,"nrold","OLD"); pn,hn,tn=jouer(NEW,3072,"nrnew","NEW")
def strip(o):
    if isinstance(o,dict): return {k:strip(v) for k,v in o.items() if k not in ("id","publie_le","created_at","premier_coup_envoi","publieLe","resultat_le","couponId","coupon_id","avertissement","user_id","contenu_hash","cotes_hash","resultat_enregistre_le")}
    if isinstance(o,list): return [strip(x) for x in o]
    return o
def sous_ensemble(a,b):  # tout ce qui existait dans a se retrouve a l'identique dans b (b peut avoir des champs en plus)
    if isinstance(a,dict): return isinstance(b,dict) and all(k in b and sous_ensemble(v,b[k]) for k,v in a.items())
    if isinstance(a,list): return isinstance(b,list) and len(a)==len(b) and all(sous_ensemble(x,y) for x,y in zip(a,b))
    return a==b
print("performance ancien:",json.dumps(strip(po))[:300]); print("performance nouveau:",json.dumps(strip(pn))[:300])
def diff(a,b,p=""):
    out=[]
    if isinstance(a,dict) and isinstance(b,dict):
        for k in a: out+= [f"{p}/{k}: absent du nouveau"] if k not in b else diff(a[k],b[k],f"{p}/{k}")
        for k in b:
            if k not in a: out.append(f"{p}/{k}: AJOUTE dans le nouveau")
    elif isinstance(a,list) and isinstance(b,list):
        if len(a)!=len(b): out.append(f"{p}: longueur {len(a)} vs {len(b)}")
        for i,(x,y) in enumerate(zip(a,b)): out+=diff(x,y,f"{p}[{i}]")
    elif a!=b: out.append(f"{p}: {a!r} vs {b!r}")
    return out
D=diff(strip(po),strip(pn)); print("DIFF performance:",sorted(set(re.sub(r"\[\d+\]","[]",x) for x in D))[:12])
D2=diff(strip(to[1]),strip(tn[1])); print("DIFF today:",sorted(set(re.sub(r"\[\d+\]","[]",x) for x in D2))[:12])
chk("statistiques de performance (abonne/administrateur): memes valeurs sur 24 coupons dont 20 avec resultat", sous_ensemble(strip(po),strip(pn)) and po["resume"]==pn["resume"], (po.get("resume"),pn.get("resume")))
chk("la performance n'est pas vide (le test compare de vraies valeurs)", po["resume"]["total"]==20 and po["resume"]["gagnes"]+po["resume"]["perdus"]==20 and len(po["historique"])==24, po["resume"])
hoi=ho[1]; hni=hn[1]
chk("vue visiteur (detail masque tant que le coupon n'est pas regle): memes valeurs", sous_ensemble(strip(hoi),strip(hni)) and len(hoi["historique"])==len(hni["historique"])==24, (len(hoi["historique"]),len(hni["historique"])))
toi=to[1].get("coupons",to[1]) if isinstance(to[1],dict) else to[1]; tni=tn[1].get("coupons",tn[1]) if isinstance(tn[1],dict) else tn[1]
chk("coupons du jour: memes contenus", sous_ensemble(strip(toi),strip(tni)), (str(toi)[:100],str(tni)[:100]))
chk("nouveaux champs seulement ajoutes: gagne_initial = gagne et rectifie = faux quand rien n'a ete rectifie", all(c.get("gagne_initial")==c.get("gagne") and c.get("rectifie") in (False,0) for c in pn["historique"]), [ (c.get("gagne"),c.get("gagne_initial"),c.get("rectifie")) for c in pn["historique"][:3]])
sys.exit(0 if summary("NON-REGRESSION STATISTIQUES SERVEUR") else 1)
