// Scan central de la plateforme (The Odds API). La cle et les credits appartiennent a la PLATEFORME: l'utilisateur
// n'a ni cle, ni credits, ni budget a gerer. Le serveur interroge le fournisseur une seule fois par ligue et par
// periode (memoire partagee entre tous les utilisateurs, appels identiques regroupes), avec des parametres imposes
// par la plateforme (bookmakers, marches): le cout ne depend donc plus du nombre d'utilisateurs, seulement du
// nombre de ligues et de la frequence de rafraichissement. Un plafond mensuel de securite arrete les appels payants;
// les dernieres donnees connues continuent alors d'etre servies. DESACTIVE tant que ODDS_PROXY_ENABLED=true et
// ODDS_API_KEY ne sont pas definis (l'application revient alors a l'ancien mode a cle personnelle).
const apiUsage = require("../services/apiUsage");
const { logSecurite } = require("../services/securityLog");
const Subscription = require("../models/Subscription");

const FOURNISSEUR = "the-odds-api";
const BASE = () => (process.env.ODDS_API_BASE || "https://api.the-odds-api.com").replace(/\/+$/, "");
const entierEnv = (nom, defaut, min, max) => Math.max(min, Math.min(max, parseInt(process.env[nom] || "", 10) || defaut));
// Duree de validite des donnees partagees, par point d'acces (secondes)
const TTL_S = () => ({
  sports: entierEnv("ODDS_TTL_SPORTS", 21600, 600, 86400),
  events: entierEnv("ODDS_TTL_EVENTS", 300, 30, 3600),
  odds: entierEnv("ODDS_CACHE_SECONDS", 600, 30, 3600),
  scores: entierEnv("ODDS_TTL_SCORES", 120, 30, 3600),
});
const PERIME_MAX_MS = 6 * 3600 * 1000; // donnees conservees pour depannage tant que le fournisseur est indisponible
const MIX_BOOKS = "pinnacle,onexbet,williamhill,betfair_ex_uk,unibet_uk,betway,paddypower,skybet,marathonbet,betsson";
const MARCHES_PERMIS = new Set(["h2h", "totals"]);
const CLE_SPORT = /^[a-z0-9_]{2,60}$/;
const cache = new Map(); // cle -> { exp, vu, statut, corps }
const enCours = new Map(); // cle -> promesse (appels identiques regroupes)

// Parametres imposes par la plateforme (le client ne choisit ni bookmakers, ni marches, ni regions)
function marches() {
  const m = (process.env.ODDS_MARKETS || "h2h").split(",").map((x) => x.trim()).filter((x) => MARCHES_PERMIS.has(x));
  return (m.length ? [...new Set(m)] : ["h2h"]).join(",");
}
function bookmakers() {
  const b = (process.env.ODDS_BOOKMAKERS || MIX_BOOKS).split(",").map((x) => x.trim()).filter((x) => /^[a-z0-9_]{2,40}$/.test(x));
  return (b.length ? b : MIX_BOOKS.split(",")).slice(0, 10).join(","); // 10 bookmakers = 1 region = 1 credit par marche et par ligue
}
function parametresImposes(point, req) {
  const p = new URLSearchParams();
  if (point === "odds") {
    p.set("bookmakers", bookmakers());
    p.set("markets", marches());
    p.set("oddsFormat", "decimal");
    p.set("dateFormat", "iso");
  } else if (point === "scores") {
    p.set("daysFrom", "1");
    p.set("dateFormat", "iso");
  } else if (point === "events") {
    p.set("dateFormat", "iso");
  }
  return p;
}

function actif() {
  return process.env.ODDS_PROXY_ENABLED === "true" && !!process.env.ODDS_API_KEY;
}

// "sports" | "odds" | "scores" | "events" (+ cle de sport), ou null si le chemin n'est pas permis
function analyserChemin(chemin) {
  const m = /^\/v4\/sports(?:\/([a-z0-9_]{2,60})\/(odds|scores|events))?\/?$/.exec(chemin);
  if (!m) return null;
  return m[1] ? { point: m[2], sport: m[1] } : { point: "sports", sport: null };
}

// Configuration publique minimale: permet a l'application de savoir si le scan central est disponible
function configPublique(_req, res) {
  res.set("Cache-Control", "no-store");
  res.json({ actif: actif(), marches: actif() ? marches() : null, validiteCotesSecondes: actif() ? TTL_S().odds : null, maxLigues: actif() ? entierEnv("ODDS_MAX_LIGUES", 5, 1, 12) : null });
}

async function interroger(cle, url, point, userId) {
  let r;
  try {
    r = await fetch(url, { signal: AbortSignal.timeout(10000), headers: { Accept: "application/json" } });
  } catch {
    return { erreur: "injoignable" }; // jamais de detail: l'adresse contient la cle
  }
  const restant = parseInt(r.headers.get("x-requests-remaining"), 10);
  const utilise = parseInt(r.headers.get("x-requests-used"), 10);
  const dernier = parseInt(r.headers.get("x-requests-last"), 10);
  // Credits reellement factures par le fournisseur (0 pour /sports et /events); a defaut d'en-tete: 1 appel
  await apiUsage.compter({ userId, fournisseur: FOURNISSEUR, pointAcces: point, depuisCache: false, unites: Number.isFinite(dernier) ? dernier : 1 });
  if (Number.isFinite(restant) || Number.isFinite(utilise)) {
    await apiUsage.enregistrerQuotaFournisseur(FOURNISSEUR, Number.isFinite(restant) ? restant : null, Number.isFinite(utilise) ? utilise : null);
  }
  apiUsage.verifierSeuils(FOURNISSEUR).catch(() => {});
  if (!r.ok) return { erreur: "refuse", statut: r.status };
  try {
    return { corps: await r.json() };
  } catch {
    return { erreur: "illisible" };
  }
}

async function relais(req, res) {
  if (!actif()) return res.status(404).json({ error: "route introuvable" });
  const cible = analyserChemin("/" + (req.params[0] || "").replace(/^\/+/, ""));
  if (!cible || (cible.sport && !CLE_SPORT.test(cible.sport))) return res.status(404).json({ error: "route introuvable" });

  const actifAbo = await Subscription.findActiveForUser(req.user.sub);
  if (!actifAbo) return res.status(402).json({ error: "abonnement actif requis" });

  const point = cible.point;
  const params = parametresImposes(point, req);
  const chemin = point === "sports" ? "/v4/sports/" : `/v4/sports/${cible.sport}/${point}/`;
  const cleCache = `${chemin}?${params.toString()}`;

  // Plafond anti-abus par utilisateur (les reponses de la memoire partagee comptent aussi)
  const lim = await apiUsage.limites();
  if (lim.quotaJourUtilisateur && (await apiUsage.utilisationJourUtilisateur(req.user.sub, FOURNISSEUR)) >= lim.quotaJourUtilisateur) {
    await logSecurite("api_quota_atteint", req, { userId: req.user.sub, detail: { portee: "utilisateur" } });
    return res.status(429).json({ error: "trop de requetes aujourd'hui, reessaie demain", code: "quota_utilisateur" });
  }

  const maintenant = Date.now();
  const enCache = cache.get(cleCache);
  const age = (e) => Math.round((maintenant - e.vu) / 1000);
  if (enCache && enCache.exp > maintenant) {
    await apiUsage.compter({ userId: req.user.sub, fournisseur: FOURNISSEUR, pointAcces: point, depuisCache: true });
    res.set("X-Cache", "HIT").set("X-Donnees-Age", String(age(enCache)));
    return res.status(200).json(enCache.corps);
  }
  const servirAncien = async (code, statutHttp, message) => {
    if (enCache && maintenant - enCache.vu < PERIME_MAX_MS) {
      await apiUsage.compter({ userId: req.user.sub, fournisseur: FOURNISSEUR, pointAcces: point, depuisCache: true });
      res.set("X-Cache", "STALE").set("X-Donnees-Age", String(age(enCache)));
      return res.status(200).json(enCache.corps);
    }
    return res.status(statutHttp).json({ error: message, code });
  };

  // Plafond mensuel de la plateforme: au-dela, plus aucun appel payant (on sert les dernieres donnees connues)
  if (lim.budgetMensuel && (await apiUsage.utilisationMois(FOURNISSEUR)) >= lim.budgetMensuel) {
    await logSecurite("api_quota_atteint", req, { userId: req.user.sub, detail: { portee: "plateforme" } });
    return servirAncien("scan_indisponible", 503, "scan momentanement indisponible, reessaie plus tard");
  }

  // Appels identiques regroupes: un seul appel au fournisseur, meme si 100 utilisateurs scannent en meme temps
  let promesse = enCours.get(cleCache);
  const createur = !promesse;
  if (createur) {
    const url = `${BASE()}${chemin}?${params.toString()}${params.toString() ? "&" : ""}apiKey=${encodeURIComponent(process.env.ODDS_API_KEY)}`;
    promesse = interroger(cleCache, url, point, req.user.sub).finally(() => enCours.delete(cleCache));
    enCours.set(cleCache, promesse);
  }
  const rep = await promesse;
  if (rep.erreur) {
    return servirAncien("scan_indisponible", 502, "scan momentanement indisponible, reessaie dans une minute");
  }
  if (createur) {
    const ttl = TTL_S()[point] * 1000;
    if (cache.size >= 300) cache.delete(cache.keys().next().value);
    cache.set(cleCache, { exp: Date.now() + ttl, vu: Date.now(), statut: 200, corps: rep.corps });
  } else {
    await apiUsage.compter({ userId: req.user.sub, fournisseur: FOURNISSEUR, pointAcces: point, depuisCache: true });
  }
  res.set("X-Cache", createur ? "MISS" : "SHARED").set("X-Donnees-Age", "0");
  return res.status(200).json(rep.corps);
}

module.exports = { relais, configPublique, actif, analyserChemin, _viderCache: () => { cache.clear(); enCours.clear(); } };
