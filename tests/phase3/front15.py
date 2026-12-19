# Site v26.15: scan sans cle, sans credits, sans budget (Service Worker REELLEMENT actif, serveur central simule).
exec(open('/tmp/audtests/lib3.py').read())
from playwright.sync_api import sync_playwright
sh("pkill -f 'node server.js'; pkill -f serveweb.py"); time.sleep(1); newdb("p3"); sh("rm -f /tmp/audtests/odds_up.jsonl /tmp/audtests/odds_fail")
sh(f"{ENVSH}; node scripts/create-admin.js admin@test.local 'AdminPass-12345'",cwd=APP)
V15="/home/claude/work/v15/pwa"
open("/tmp/audtests/webroot.txt","w").write(V15)
web=subprocess.Popen(["python3","/tmp/audtests/serveweb.py"],preexec_fn=os.setsid); time.sleep(1)
BASE="http://localhost:8099/index.html"; KEY="CLE-SECRETE-PLATEFORME-12345"
ON=f"export ODDS_PROXY_ENABLED=true ODDS_API_KEY={KEY} ODDS_API_BASE=http://localhost:9911 ODDS_BUDGET_MENSUEL=400 ODDS_MAX_LIGUES=6;"
start(3082,extra=ON,name="ON"); start(3081,name="OFF")
def T(pg,js): return pg.evaluate(js)
def ctxfor(b,port):
    ctx=b.new_context(service_workers="allow")
    ctx.add_init_script(f"try{{ if(!localStorage.getItem('cotes20.backend')) localStorage.setItem('cotes20.backend','http://localhost:{port}/api/v1')}}catch(e){{}}")
    return ctx
def inscrire(pg,em,pw="MotDePasse-12345"):
    pg.click("#tab-reg"); pg.fill("#a-email",em); pg.fill("#a-pw",pw); pg.click("#a-btn"); pg.wait_for_timeout(2500)
def visible(pg,idn): return T(pg,f"(()=>{{const e=document.getElementById('{idn}');if(!e)return false;const r=e.getBoundingClientRect();return getComputedStyle(e).display!=='none'&&r.width>0}})()")
with sync_playwright() as p:
    b=p.chromium.launch()
    # ================= A. scan central actif =================
    ctx=ctxfor(b,3082); pg=ctx.new_page(); errs=[]; reqs=[]
    pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("request",lambda r:reqs.append(r.url))
    pg.goto(BASE); pg.evaluate("navigator.serviceWorker.ready.then(()=>1)"); pg.wait_for_timeout(600); pg.reload(); pg.wait_for_timeout(800)
    chk("Service Worker actif et controle la page", T(pg,"!!navigator.serviceWorker.controller"))
    chk("version v26.15 affichee", T(pg,"document.getElementById('ver').textContent")=="v26.15")
    inscrire(pg,"central1@exemple.com")
    chk("connecte: l'application est affichee", visible(pg,"app"))
    pg.evaluate("showView('matchs')"); pg.wait_for_timeout(800)
    chk("scan central detecte (CENTRAL vrai, classe 'central' sur la page)", T(pg,"CENTRAL===true && document.body.classList.contains('central')"))
    pg.evaluate("document.getElementById('scan-settings').open=true"); pg.wait_for_timeout(300)
    for idn,lab in [("l-key","champ de cle API"),("key-setup","encadre 'cree une cle gratuite'"),("key-block","bloc cle"),("l-credits","ligne de credits"),("l-budget","budget de credits par jour"),("l-cost","cout maximal"),("l-regions","choix de bookmakers"),("l-markets","choix de marches"),("l-scores","scores payants")]:
        chk(f"l'utilisateur ne voit pas: {lab}", not visible(pg,idn))
    page_txt=T(pg,"document.body.innerText")
    chk("aucun mot 'credit', 'cle API' ou 'budget' dans l'ecran des matchs (hors aide masquee)", not re.search(r"cr[ée]dit|cl[ée] API|budget",T(pg,"document.getElementById('view-matchs')?document.getElementById('view-matchs').innerText:document.body.innerText"),re.I), T(pg,"document.body.innerText")[:200])
    pg.fill("#l-min","5")
    pg.click("#l-btn"); pg.wait_for_timeout(6000)
    st=T(pg,"document.getElementById('l-status').innerText"); res=T(pg,"document.getElementById('l-results').innerText")
    chk("scan sans cle: des resultats s'affichent", "Beta United" in res or "Alpha FC" in res, (st[:150],res[:150]))
    chk("message d'etat sans credit, sans cle, sans budget", not re.search(r"cr[ée]dit|cl[ée]|budget|quota",st,re.I), st)
    chk("aucune requete vers le fournisseur ni vers le relais Netlify /oddsapi", not any("the-odds-api.com" in u or "/oddsapi" in u for u in reqs), [u for u in reqs if "odds" in u][:4])
    chk("les requetes de cotes vont au serveur de la plateforme, sans cle ni parametre de cout", any("/api/v1/odds/v4/sports" in u for u in reqs) and not any("apiKey" in u or "markets=" in u or "regions=" in u or "bookmakers=" in u for u in reqs), [u for u in reqs if "/odds" in u][:3])
    ls=json.loads(T(pg,"JSON.stringify(Object.fromEntries(Object.keys(localStorage).map(k=>[k,localStorage.getItem(k)])))"))
    chk("rien de cle/credit/budget stocke dans le navigateur", not any(k in ls for k in ("cotes20.apikey","cotes20.spend","cotes20.budget","cotes20.remaining","cotes20.oddscache")), list(ls))
    chk("aucune erreur JavaScript", errs==[], errs)
    # deuxieme scan immediat: memoire partagee du serveur, pas de nouveau cout
    nb=sum(1 for l in open("/tmp/audtests/odds_up.jsonl") if "/odds/" in l)
    pg.click("#l-btn"); pg.wait_for_timeout(4000)
    nb2=sum(1 for l in open("/tmp/audtests/odds_up.jsonl") if "/odds/" in l)
    chk("2e scan immediat: aucun nouvel appel payant au fournisseur (donnees partagees)", nb2==nb, (nb,nb2))
    # autre utilisateur, autre appareil: aucune configuration, scan direct
    ctx2=ctxfor(b,3082); pg2=ctx2.new_page(); pg2.goto(BASE); pg2.wait_for_timeout(700)
    inscrire(pg2,"central2@exemple.com"); pg2.evaluate("showView('matchs')"); pg2.evaluate("document.getElementById('scan-settings').open=true"); pg2.wait_for_timeout(500); pg2.fill("#l-min","5"); pg2.click("#l-btn"); pg2.wait_for_timeout(5000)
    nb3=sum(1 for l in open("/tmp/audtests/odds_up.jsonl") if "/odds/" in l)
    chk("2e utilisateur (nouvel appareil): scanne sans aucune configuration", "Beta United" in T(pg2,"document.getElementById('l-results').innerText"))
    chk("...et n'ajoute aucun appel payant (meme donnees)", nb3==nb, (nb,nb3))
    # contenu des caches du Service Worker
    ct=pg.evaluate("""async()=>{let t='';for(const k of await caches.keys()){const c=await caches.open(k);for(const r of await c.keys()){t+=r.url+'\\n'}}return t}""")
    chk("le cache du Service Worker ne contient aucune requete de cotes ni de cle", "/odds" not in ct and "apiKey" not in ct and KEY not in ct)
    pgtxt=T(pg,"document.documentElement.outerHTML"); chk("la cle de la plateforme n'est nulle part dans la page", KEY not in pgtxt)
    # fournisseur en panne: message clair, aucune notion de credit
    stop("ON"); open("/tmp/audtests/odds_fail","w").write("1"); start(3082,extra=ON,name="ON")   # redemarrage: memoire vide + fournisseur en panne
    ctx3=ctxfor(b,3082); pg3=ctx3.new_page(); pg3.goto(BASE); pg3.wait_for_timeout(600); inscrire(pg3,"central3@exemple.com")
    pg3.evaluate("showView('matchs')"); pg3.wait_for_timeout(500)
    pg3.click("#l-btn"); pg3.wait_for_timeout(5000)
    st=T(pg3,"document.getElementById('l-status').innerText")
    chk("fournisseur en panne: message clair 'indisponible', sans credit ni cle", re.search(r"indisponible|aucun match|r[ée]essaie",st,re.I) and not re.search(r"cr[ée]dit|cl[ée]|quota",st,re.I), st)
    os.remove("/tmp/audtests/odds_fail")
    # ================= B. scan central non active: ancien mode en secours =================
    ctxb=ctxfor(b,3081); pgb=ctxb.new_page(); pgb.goto(BASE); pgb.wait_for_timeout(700); inscrire(pgb,"legacy1@exemple.com")
    pgb.evaluate("showView('matchs')"); pgb.wait_for_timeout(600)
    chk("serveur sans scan central: ancien mode (CENTRAL faux), champ de cle disponible", T(pgb,"CENTRAL===false && !document.body.classList.contains('central')") and T(pgb,"!!document.getElementById('l-key')"))
    pgb.click("#l-btn"); pgb.wait_for_timeout(800)
    chk("ancien mode: sans cle, le message d'aide a la cle reste affiche", "cl" in T(pgb,"document.getElementById('l-status').innerText").lower())
    b.close()
web.terminate()
stop("ON"); stop("OFF")
ok=summary("FRONT v26.15"); sys.exit(0 if ok else 1)
