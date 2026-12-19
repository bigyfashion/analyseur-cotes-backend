# Lot O: non-regression des algorithmes d'analyse cote navigateur. Memes entrees, ancien site (v26.11) contre nouveau (v26.14).
import subprocess, json, time, os, sys, signal, hashlib
from playwright.sync_api import sync_playwright
web=subprocess.Popen(["python3","/tmp/audtests/serveweb.py"],preexec_fn=os.setsid); time.sleep(1)
JS = r"""
() => {
  let s=12345; const rnd=()=>{ s=(s*1664525+1013904223)%4294967296; return s/4294967296; };
  const R={};
  const f=x=>typeof x==='number'?Math.round(x*1e12)/1e12:x;
  R.poisson=[]; for(let l=0.1;l<=6;l+=0.37) for(let k=0;k<=8;k++) R.poisson.push(f(poissonP(l,k)));
  R.implied=[]; R.ev=[]; R.kelly=[]; R.pct=[]; R.money=[];
  for(let o=1;o<=30;o+=0.73){ R.implied.push(f(implied(o))); for(let p=0.02;p<1;p+=0.11){ R.ev.push(f(ev(o,p))); R.kelly.push(f(kelly(o,p))); } }
  for(let x=-0.5;x<2;x+=0.173){ R.pct.push(pct(x,1)); R.pct.push(pct(x,3)); R.money.push(money(x*1234.567)); }
  R.num=["1,5","2.75"," 3 ","abc","","0,0001"].map(v=>String(num(v)));
  R.norm=["Manchester United FC","Paris Saint-Germain","  Real  Madrid ","Atlético de Madrid","1. FC Köln"].map(v=>normName(v));
  // analyzeProp sur 400 cas
  const books=["Pinnacle","Bet365","Betfair","Unibet","William Hill","DraftKings","FanDuel","Bovada","Sportsbet"];
  R.analyze=[];
  for(let i=0;i<400;i++){
    const n=1+Math.floor(rnd()*9), bs=[]; let best=0;
    for(let j=0;j<n;j++){ const price=+(1.1+rnd()*(i%7===0?12:4)).toFixed(2); const prob=Math.min(0.97,(1/price)*(0.93+rnd()*0.1)); bs.push({book:books[(j+i)%books.length],price,prob}); if(price>best)best=price; }
    const consensus=bs.reduce((a,b)=>a+b.prob,0)/bs.length;
    const an=analyzeProp({books:bs.slice().sort((a,b)=>b.price-a.price),best},consensus);
    for(const k in an) if(typeof an[k]==='number') an[k]=f(an[k]);
    R.analyze.push(an);
  }
  // generateCombos sur un scan synthetique, pour 4 paliers (le palier 20 apres confirmation)
  liveProps=[];
  for(let i=0;i<40;i++){
    const best=+(1.25+rnd()*2.2).toFixed(2), consensus=Math.min(0.9,(1/best)*(0.92+rnd()*0.1));
    liveProps.push({an:{verdict:"Valeur possible",vClass:"pos",score:60,edge:0.02,outlier:false,kellyQ:0.01,refProb:consensus,sharpName:null},liveScore:null,
      match:"Equipe "+i+" vs Adversaire "+i, league:"Ligue "+(i%5), started:false, below:false, ts:1900000000000+i*3600000, commence:"jour "+i,
      marketKey:"h2h", marketFr:"Resultat", selectionFr:"Equipe "+i, best, bestBook:"Bet365", consensus, evVal:consensus*best-1, nBooks:5, books:[{book:"Bet365",price:best,prob:consensus}], checked:false});
  }
  R.combos={};
  for(const t of [4,5,10,20]){ comboTargetVal=t; riskConfirmed=true; generateCombos(); R.combos[t]=document.getElementById('l-combos').innerText.replace(/\s+/g,' ').trim(); }
  // Poisson (matchs)
  R.runPoisson=[];
  for(const [a,b,c,d] of [[1.5,1.1,1.2,1.3],[2.2,0.8,0.9,1.9],[0.7,1.6,1.4,0.6],[1.0,1.0,1.0,1.0]]){
    document.getElementById('p-hname').value='Domicile'; document.getElementById('p-aname').value='Exterieur';
    document.getElementById('p-hgf').value=a; document.getElementById('p-hga').value=b; document.getElementById('p-agf').value=c; document.getElementById('p-aga').value=d;
    runPoisson(); R.runPoisson.push(document.getElementById('p-out').innerText.replace(/\s+/g,' ').trim());
  }
  // Simulateur de bankroll avec generateur aleatoire fixe
  R.sim=[];
  for(const [bk,st,od,p,n] of [[1000,2,2.0,55,100],[500,5,3.5,30,200],[2000,1,1.5,70,50]]){
    s=987654; Math.random=rnd;
    document.getElementById('s-bk').value=bk; document.getElementById('s-stake').value=st; document.getElementById('s-odds').value=od; document.getElementById('s-p').value=p; document.getElementById('s-n').value=n;
    refreshSimHeader(); runSim();
    R.sim.push({ev:document.getElementById('s-ev').textContent,kelly:document.getElementById('s-kelly').textContent,stats:document.getElementById('sim-stats').innerText.replace(/\s+/g,' ').trim(),chart:(document.getElementById('chart').innerHTML.match(/d="[^"]+"/g)||[]).join('|')});
  }
  // Statistiques locales d'equipes (base integree)
  R.local=["Arsenal","Liverpool","Real Madrid","Paris Saint-Germain","Inter","Bayern Munich","Equipe inconnue xyz"].map(n=>{ const r=localTeamStats(n); return r?{n:r.n,gf:f(r.gf),ga:f(r.ga),name:r.name}:null; });
  return JSON.stringify(R);
}
"""
def run(root,label):
    open("/tmp/audtests/webroot.txt","w").write(root)
    with sync_playwright() as p:
        b=p.chromium.launch(); c=b.new_context(service_workers="block"); pg=c.new_page(); errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
        pg.goto("http://localhost:8099/index.html"); pg.wait_for_timeout(1200)
        out=pg.evaluate(JS); b.close()
    json.dump(json.loads(out),open(f"/tmp/audtests/nonreg_{label}.json","w"),indent=0,sort_keys=True); return json.loads(out),errs
try:
    A,ea=run("/home/claude/work/v11/pwa","v11"); B,eb=run("/home/claude/work/v15/pwa","v15")
finally:
    os.killpg(os.getpgid(web.pid),signal.SIGTERM)
res=[]
def chk(n,ok,i=""): res.append(ok); print(("PASS " if ok else "FAIL ")+n+("" if ok else " | "+str(i)[:300]))
chk("aucune erreur JavaScript (ancien et nouveau site)", ea==[] and eb==[], (ea,eb))
detail={"poisson":"poissonP: 16x9 valeurs","implied":"cote implicite","ev":"valeur attendue (grille cote x probabilite)","kelly":"fraction de Kelly (grille)","pct":"formatage des pourcentages","money":"formatage des montants","num":"lecture des nombres","norm":"normalisation des noms d'equipes","analyze":"analyse d'une selection (verdict, score, edge, Kelly): 400 cas","combos":"generateur de combines (paliers 4, 5, 10, 20)","runPoisson":"modele de Poisson (4 matchs)","sim":"simulateur de bankroll (3 scenarios, hasard fixe)","local":"statistiques locales d'equipes"}
for k,lib in detail.items():
    chk(f"identique avant/apres: {lib}", A.get(k)==B.get(k), (str(A.get(k))[:120], str(B.get(k))[:120]))
h=lambda o: hashlib.sha256(json.dumps(o,sort_keys=True).encode()).hexdigest()[:16]
print("empreintes", h(A), h(B))
print(f"\n== NON-REGRESSION ALGORITHMES SITE: {sum(res)}/{len(res)} ==")
sys.exit(0 if all(res) else 1)
