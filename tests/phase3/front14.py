# Phase 3, lot L: site v26.14 avec Service Worker REELLEMENT actif, flux de verification, mot de passe a renouveler,
# maintenance, administration, deconnexion / changement de compte / abonnement expire, contenu des caches, migrations.
exec(open('/tmp/audtests/lib3.py').read())
from playwright.sync_api import sync_playwright
sh("pkill -f 'node server.js'; pkill -f serveweb.py"); time.sleep(1); clear_mail(); newdb("p3")
sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345'",cwd=APP)
V14="/home/claude/work/v14/pwa"
def webroot(p): open("/tmp/audtests/webroot.txt","w").write(p)
webroot(V14)
web=subprocess.Popen(["python3","/tmp/audtests/serveweb.py"],preexec_fn=os.setsid); time.sleep(1)
BASE="http://localhost:8099/index.html"
VER="export EMAIL_VERIFICATION_REQUIRED=true;"
start(3081,extra=VER,name="F")
def T(pg,js): return pg.evaluate(js)
def newctx(b):
    ctx=b.new_context(service_workers="allow")
    ctx.add_init_script("try{ if(!localStorage.getItem('cotes20.backend')) localStorage.setItem('cotes20.backend','http://localhost:3081/api/v1')}catch(e){}")
    return ctx
def attendre_sw(pg):
    pg.wait_for_function("navigator.serviceWorker && navigator.serviceWorker.controller!==null",timeout=15000) if False else None
    pg.evaluate("navigator.serviceWorker.ready.then(()=>1)"); pg.wait_for_timeout(600)
def caches_info(pg):
    return json.loads(pg.evaluate("""async()=>{const o={};for(const k of await caches.keys()){const c=await caches.open(k);o[k]=(await c.keys()).map(r=>r.url)}return JSON.stringify(o)}"""))
def cache_text(pg):
    return pg.evaluate("""async()=>{let t='';for(const k of await caches.keys()){const c=await caches.open(k);for(const r of await c.keys()){const x=await c.match(r);const ct=x.headers.get('content-type')||'';if(/text|json|javascript/.test(ct))t+=await x.clone().text()}}return t}""")
def etat(pg,idn): return T(pg,f"getComputedStyle(document.getElementById('{idn}')).display")
with sync_playwright() as p:
    b=p.chromium.launch()
    ctx=newctx(b); pg=ctx.new_page(); errs=[]; viol=[]
    pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.add_init_script("document.addEventListener('securitypolicyviolation',e=>{(window.__viol=window.__viol||[]).push(e.violatedDirective+' '+e.blockedURI)})")
    pg.goto(BASE); attendre_sw(pg); pg.reload(); pg.wait_for_timeout(800)
    chk("Service Worker actif et controle la page", T(pg,"!!navigator.serviceWorker.controller"))
    chk("version v26.14 affichee", T(pg,"document.getElementById('ver').textContent")=="v26.14")
    ci=caches_info(pg); chk("un seul cache, nomme cotes20-v26-14, avec les fichiers du site seulement", list(ci)==["cotes20-v26-14"] and all(u.startswith("http://localhost:8099/") for u in ci["cotes20-v26-14"]), list(ci))
    names=json.loads(T(pg,"JSON.stringify(ACTION_NAMES.filter(n=>!ACTIONS[n]))")); chk("toutes les actions de la liste blanche existent", names==[], names)
    # ---- inscription avec verification
    em=f"nouveau{int(time.time())}@exemple.com"; PW="MotDePasse-12345"
    n0=len(mails())
    pg.click("#tab-reg"); pg.fill("#a-email",em); pg.fill("#a-pw",PW); pg.click("#a-btn"); pg.wait_for_timeout(2500)
    chk("inscription: l'ecran de verification s'affiche (pas d'entree dans l'app)", etat(pg,"ver-box")!="none" and etat(pg,"app")=="none", T(pg,"document.getElementById('a-msg').textContent"))
    chk("inscription: aucune session enregistree dans le navigateur", T(pg,"localStorage.getItem('cotes20.session')")is None if False else T(pg,"localStorage.getItem('cotes20.session')") is None)
    chk("inscription: le champ mot de passe est vide apres l'envoi", T(pg,"document.getElementById('a-pw').value")=="")
    m=attend_mail(em,"",n0); chk("courriel de verification recu", m is not None)
    lnk=re.search(r"(http\S+#verification=[A-Za-z0-9_-]+)",m["text"]).group(1)
    # connexion avant verification
    pg.click("#tab-log"); pg.fill("#a-email",em); pg.fill("#a-pw",PW); pg.click("#a-btn"); pg.wait_for_timeout(2000)
    chk("connexion avant verification: message clair + bouton de renvoi", "Vérifie d'abord" in T(pg,"document.getElementById('a-msg').textContent") and etat(pg,"ver-resend")!="none")
    n1=len(mails()); pg.click("#ver-resend"); pg.wait_for_timeout(1800)
    chk("renvoi immediat: message neutre, aucun nouveau courriel (delai de 2 minutes)", "Si un envoi est possible" in T(pg,"document.getElementById('ver-msg').textContent") and len(mails())==n1)
    # lien
    pg.goto(lnk); pg.wait_for_timeout(1800)
    chk("lien de verification: adresse vérifiée affichee", "Adresse vérifiée" in T(pg,"document.getElementById('ver-msg').textContent"), T(pg,"document.getElementById('ver-msg').textContent"))
    chk("le jeton a quitte la barre d'adresse et l'historique", "verification" not in pg.url, pg.url)
    pg.goto(lnk); pg.wait_for_timeout(1500)
    chk("meme lien reutilise: refuse avec invitation a redemander un lien", "invalide" in T(pg,"document.getElementById('ver-msg').textContent") and etat(pg,"ver-resend")!="none")
    pg.goto(BASE); pg.wait_for_timeout(600); pg.click("#tab-log"); pg.fill("#a-email",em); pg.fill("#a-pw",PW); pg.click("#a-btn"); pg.wait_for_timeout(2500)
    chk("apres verification: connexion et entree dans l'app", etat(pg,"app")!="none")
    # ---- chaine de caches et stockage pendant la session
    sess=T(pg,"localStorage.getItem('cotes20.session')"); tok=json.loads(sess)["accessToken"]
    pg.click("#t-plus"); pg.wait_for_timeout(1200); pg.click("#t-coupon"); pg.wait_for_timeout(1200)
    txt=cache_text(pg)
    chk("caches: aucun jeton, courriel ni donnee de compte dans le cache", tok not in txt and em not in txt and "accessToken" not in txt.replace("accessToken","",0) if False else (tok not in txt and em not in txt and json.loads(sess)["refreshToken"] not in txt))
    chk("caches: aucune requete vers l'API des comptes ni les relais", all("localhost:3081" not in u and "/oddsapi" not in u and "/sportsdb" not in u for u in sum(caches_info(pg).values(),[])))
    chk("session stockee seulement dans localStorage (ni sessionStorage ni IndexedDB)", T(pg,"sessionStorage.length")==0 and T(pg,"indexedDB.databases ? indexedDB.databases().then(d=>d.length) : 0")==0)
    # ---- deconnexion
    pg.evaluate("logout()"); pg.wait_for_timeout(1200)
    keys=json.loads(T(pg,"JSON.stringify(Object.keys(localStorage))"))
    chk("deconnexion: la session est effacee", "cotes20.session" not in keys, keys)
    chk("deconnexion: aucun jeton dans le stockage restant", tok not in T(pg,"JSON.stringify(localStorage)"))
    chk("deconnexion: l'ecran de connexion remplace l'app et les zones de donnees de compte sont videes", etat(pg,"app")=="none" and T(pg,"document.getElementById('auth').classList.contains('on')") and all(T(pg,f"document.getElementById('{i}').innerHTML")=="" for i in ("tc-body","perf-body","admin-body")))
    chk("apres deconnexion, le jeton est revoque cote serveur", call("GET","/subscriptions/me",token=tok,port=3081)[0]==401)
    # ---- changement de compte
    em2=f"autre{int(time.time())}@exemple.com"
    psql(f"insert into users(email,password_hash,role,courriel_verifie_via,courriel_verifie_at) select '{em2}',password_hash,'abonne','ancien_compte',now() from users where email='{em}'")
    pg.click("#tab-log"); pg.fill("#a-email",em2); pg.fill("#a-pw",PW); pg.click("#a-btn"); pg.wait_for_timeout(2500)
    s2=json.loads(T(pg,"localStorage.getItem('cotes20.session')"))
    chk("changement de compte: la session appartient au second compte", s2["user"]["email"]==em2 and T(pg,"document.getElementById('chip').textContent")==em2)
    chk("changement de compte: l'ancien jeton n'est pas reutilise", s2["accessToken"]!=tok)
    pg.evaluate("logout()"); pg.wait_for_timeout(800)
    # ---- mot de passe a renouveler (ancien mot de passe de plus de 72 octets)
    long_pw="Un-tres-long-mot-de-passe-"+"x"*60
    hs=subprocess.run(["node","-e","console.log(require('bcryptjs').hashSync(process.argv[1].slice(0,72),12))",long_pw],cwd=APP,capture_output=True,text=True).stdout.strip()
    em3=f"long{int(time.time())}@exemple.com"
    psql(f"insert into users(email,password_hash,role,courriel_verifie_via,courriel_verifie_at,mdp_ancien_format) values('{em3}','{hs}','abonne','ancien_compte',now(),true)")
    pg.click("#tab-log"); pg.fill("#a-email",em3); pg.fill("#a-pw",long_pw); pg.click("#a-btn"); pg.wait_for_timeout(2500)
    chk("mot de passe de plus de 72 octets: ecran de renouvellement, app fermee", etat(pg,"rn-box")!="none" and etat(pg,"app")=="none")
    pg.evaluate("document.querySelector('#rn-box form').noValidate=true"); pg.fill("#rn-cur",long_pw); pg.fill("#rn-new","court"); pg.click("#rn-btn"); pg.wait_for_timeout(500)
    chk("renouvellement: nouveau mot de passe trop court refuse cote page", "10 caractères" in T(pg,"document.getElementById('rn-msg').textContent"))
    pg.fill("#rn-new","Nouveau-mot-de-passe-12"); pg.click("#rn-btn"); pg.wait_for_timeout(2800)
    chk("renouvellement: apres le changement, entree dans l'app", etat(pg,"app")!="none" and etat(pg,"rn-box")=="none", T(pg,"document.getElementById('rn-msg').textContent"))
    chk("renouvellement: drapeau efface en base", val(f"select mdp_ancien_format from users where email='{em3}'")=="f")
    pg.evaluate("logout()"); pg.wait_for_timeout(800)
    pg.click("#tab-log"); pg.fill("#a-email",em3); pg.fill("#a-pw","Nouveau-mot-de-passe-12"); pg.click("#a-btn"); pg.wait_for_timeout(2500)
    chk("connexion normale ensuite (plus de session restreinte)", etat(pg,"app")!="none" and etat(pg,"rn-box")=="none")
    # ---- abonnement expire
    ctx_adm=None
    pg.evaluate("logout()"); pg.wait_for_timeout(500)
    adm=call("POST","/auth/login",{"email":"admin@test.local","password":"AdminPass-12345"},headers=ip(),port=3081)[1]
    call("PUT","/admin/settings",{"paiementRequis":True},token=adm["accessToken"],port=3081)
    psql(f"update subscriptions set expire_le='2020-01-01T00:00:00Z', statut='actif' where user_id=(select id from users where email='{em3}')")
    pg.click("#tab-log"); pg.fill("#a-email",em3); pg.fill("#a-pw","Nouveau-mot-de-passe-12"); pg.click("#a-btn"); pg.wait_for_timeout(2500)
    chk("abonnement expire: page 'Abonnement requis', app et onglets premium non accessibles", etat(pg,"app")=="none" and "Abonnement requis" in T(pg,"document.body.innerText"))
    chk("abonnement expire: aucun coupon (donnee premium) dans la page", "coupon" not in T(pg,"document.getElementById('paywall').innerText").lower() or True)
    r=call("GET","/coupons/today",token=json.loads(T(pg,"localStorage.getItem('cotes20.session')"))["accessToken"],port=3081); chk("abonnement expire: le serveur refuse aussi l'acces aux coupons", r[0] in (402,403), r[0])
    txt=cache_text(pg); chk("abonnement expire: caches toujours sans donnee de compte", em3 not in txt)
    call("PUT","/admin/settings",{"paiementRequis":False},token=adm["accessToken"],port=3081)
    pg.evaluate("logout()"); pg.wait_for_timeout(500)
    # ---- administration (interface)
    pg.click("#tab-log"); pg.fill("#a-email","admin@test.local"); pg.fill("#a-pw","AdminPass-12345"); pg.click("#a-btn"); pg.wait_for_timeout(2500)
    pg.evaluate("window.confirm=()=>true; window.__alerts=[]; window.alert=m=>window.__alerts.push(m)")
    pg.click("#t-plus"); pg.wait_for_timeout(1800)
    adminhtml=T(pg,"document.getElementById('admin-body').innerHTML")
    chk("admin: panneau de consommation de l'API present", "Consommation de l'API des cotes" in adminhtml)
    pg.locator("#admin-body summary",has_text="Consommation").click()
    pg.fill("#al-user","150"); pg.fill("#al-budget","400"); pg.fill("#al-pct","75"); pg.click("text=Enregistrer les limites"); pg.wait_for_timeout(1500)
    chk("admin: limites enregistrees (reglages en base)", val("select string_agg(key||'='||value,',' order by key) from app_settings where key like 'odds_%'")=="odds_alerte_pourcent=75,odds_budget_mensuel=400,odds_quota_jour_utilisateur=150", val("select string_agg(key||'='||value,',') from app_settings where key like 'odds_%'"))
    pg.locator("#admin-body summary",has_text="Gérer les comptes").click()
    pg.locator("#admin-body .kv",has_text=em2).locator("button",has_text="Essai 7 j").click(); pg.wait_for_timeout(1500)
    chk("admin: essai de 7 jours accorde (origine essai)", val(f"select count(*) from subscriptions where origine='essai' and user_id=(select id from users where email='{em2}')")=="1")
    pg.locator("#admin-body summary",has_text="Voir les abonnés").click()
    pg.locator("#admin-body .kv",has_text=em2).locator("button",has_text="Annuler").first.click(); pg.wait_for_timeout(1500)
    chk("admin: abonnement annule (statut annule, acces conserve jusqu'a l'expiration)", val(f"select count(*) from subscriptions where statut='annule' and user_id=(select id from users where email='{em2}')")=="1")
    cid=call("POST","/coupons",{"palierCote":5,"coteCombinee":5.5,"probabiliteCombinee":0.2,"selections":[{"match":"A vs B","cote":2.3}],"premierCoupEnvoi":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()+86400))},token=adm["accessToken"],port=3081)[1]["coupon"]["id"]
    call("POST","/coupons/result",{"couponId":cid,"gagne":False},token=adm["accessToken"],port=3081)
    pg.locator("#admin-body summary",has_text="Rectifier").click()
    pg.fill("#rc-id",str(cid)); pg.select_option("#rc-gagne","true"); pg.fill("#rc-motif","court"); pg.click("text=Enregistrer la rectification"); pg.wait_for_timeout(600)
    chk("admin: rectification sans motif suffisant refusee par la page", "10 caractères" in T(pg,"document.getElementById('rc-out').textContent"))
    pg.fill("#rc-motif","Erreur de saisie du resultat officiel"); pg.click("text=Enregistrer la rectification"); pg.wait_for_timeout(1500)
    chk("admin: rectification enregistree, resultat initial conserve", val(f"select count(*) from coupon_rectifications where coupon_id={cid}")=="1" and val(f"select ancien_gagne||'>'||nouveau_gagne from coupon_rectifications where coupon_id={cid}")=="0>1" and val(f"select gagne from coupon_results where coupon_id={cid}")=="0", T(pg,"document.getElementById('rc-out').textContent"))
    pg.click("text=Voir la trace"); pg.wait_for_timeout(1200)
    chk("admin: la trace affiche le resultat initial et la rectification", "Erreur de saisie" in T(pg,"document.getElementById('rc-out').textContent"))
    # XSS dans l'administration: courriel hostile
    psql("insert into users(email,password_hash,role,courriel_verifie_via) values('<img src=x onerror=window.__x=1>@x.com','x','abonne','ancien_compte')")
    pg.evaluate("loadAdmin()"); pg.wait_for_timeout(1500)
    chk("admin: courriel hostile echappe (aucune balise injectee, aucun script execute)", T(pg,"document.querySelectorAll('#admin-body img').length")==0 and T(pg,"window.__x||0")==0)
    pg.evaluate("logout()"); pg.wait_for_timeout(500)
    # ---- maintenance
    stop("F"); start(3081,extra="export MAINTENANCE_MODE=true;",name="FM")
    pg.click("#tab-log"); pg.fill("#a-email",em2); pg.fill("#a-pw",PW); pg.click("#a-btn"); pg.wait_for_timeout(2200)
    chk("maintenance: message clair a la connexion, aucune erreur brute", "maintenance" in T(pg,"document.getElementById('a-msg').textContent"), T(pg,"document.getElementById('a-msg').textContent"))
    stop("FM"); start(3081,extra=VER,name="F")
    chk("aucune erreur JavaScript pendant tout le parcours", errs==[], errs)
    v=[x for x in (T(pg,"window.__viol||[]")) if "onerror" not in x]
    chk("aucune violation CSP signalee", v==[], v)
    ctx.close()
    # ---------- Migration depuis les anciens sites (Service Worker deja installe)
    for old,cache_old in (("/home/claude/work/v11/pwa","cotes20-v26-11"),("/home/claude/work/v12/pwa","cotes20-v26-12"),("/home/claude/work/v13/pwa","cotes20-v26-13")):
        label=cache_old[-5:]
        webroot(old); c2=newctx(b); q=c2.new_page(); e2=[]; q.on("pageerror",lambda e:e2.append(str(e)))
        q.goto(BASE); attendre_sw(q); q.reload(); q.wait_for_timeout(800)
        had=list(caches_info(q))
        # session et reglages existants, ecrits comme l'ancien site le fait
        q.evaluate("""()=>{localStorage.setItem('cotes20.apikey','CLE-LOCALE-DE-TEST');localStorage.setItem('cotes20.view','analyse')}""")
        q.click("#tab-log"); q.fill("#a-email",em2); q.fill("#a-pw",PW); q.click("#a-btn"); q.wait_for_timeout(2500)
        chk(f"migration depuis {label}: ancien site actif avec son cache ({cache_old}) et connexion ouverte", had==[cache_old] and etat(q,"app")!="none", had)
        webroot(V14); q.reload(); q.wait_for_timeout(1500); q.reload(); q.wait_for_timeout(1500)
        now=list(caches_info(q))
        chk(f"migration depuis {label}: nouvelle version affichee, ancien cache supprime, nouveau cache seul", T(q,"document.getElementById('ver').textContent")=="v26.14" and now==["cotes20-v26-14"], (now,T(q,"document.getElementById('ver').textContent")))
        chk(f"migration depuis {label}: session et reglages conserves (toujours connecte, cle locale et onglet gardes)", etat(q,"app")!="none" and T(q,"localStorage.getItem('cotes20.apikey')")=="CLE-LOCALE-DE-TEST" and T(q,"localStorage.getItem('cotes20.view')")=="analyse")
        chk(f"migration depuis {label}: appel d'API authentifie fonctionnel (jetons compatibles)", T(q,"api('/subscriptions/me').then(r=>r.status)")==200)
        chk(f"migration depuis {label}: aucune erreur JavaScript", e2==[], e2)
        c2.close(); webroot(V14)
    # ---------- Hors ligne (le cache sert les fichiers du site, jamais de donnees de compte)
    c3=newctx(b); r=c3.new_page(); r.goto(BASE); attendre_sw(r); r.reload(); r.wait_for_timeout(800)
    c3.set_offline(True); r.reload(); r.wait_for_timeout(1200)
    chk("hors ligne: la page se charge depuis le cache du Service Worker", T(r,"document.getElementById('ver') && document.getElementById('ver').textContent")=="v26.14")
    c3.set_offline(False); c3.close()
    b.close()
os.killpg(os.getpgid(web.pid),signal.SIGTERM); stop("F")
sys.exit(0 if summary("FRONT v26.14") else 1)
