// Relais SERVEUR vers The Odds API (lot M). DESACTIVE par defaut: il ne repond (404) que si
// ODDS_PROXY_ENABLED=true et ODDS_API_KEY est definie. Il ne remplace pas le fonctionnement actuel
// (cle personnelle de chaque utilisateur, relais Netlify): c'est la brique pour un modele ou la cle
// appartient a la plateforme (docs/ARCHITECTURE_ODDS_API.md, option B). La cle reste cote serveur, les
// chemins et parametres sont limites a une liste blanche, les reponses sont mises en cache quelques
// secondes et chaque utilisateur a un plafond journalier; le budget mensuel de la plateforme est plafonne.
const apiUsage = require("../services/apiUsage");
const { logSecurite } = require("../services/securityLog");
const Subscription = require("../models/Subscription");

const FOURNISSEUR = "the-odds-api";
const BASE = () => (process.env.ODDS_API_BASE || "https://api.the-odds-api.com").replace(/\/+$/, "");
const CACHE_MS = () => Math.max(0, Math.min(600, parseInt(process.env.ODDS_CACHE_SECONDS || "60", 10) || 0)) * 1000;
const PARAMS_PERMIS = new Set(["regions", "markets", "oddsFormat", "dateFormat", "eventIds", "daysFrom", "bookmakers", "all"]);
const VALEUR_OK = /^[A-Za-z0-9_,.:\-]{1,200}$/;
const CLE_SPORT = /^[a-z0-9_]{2,60}$/;
const cache = new Map(); // cle -> { exp, statut, corps }

function actif() {
  return process.env.ODDS_PROXY_ENABLED === "true" && !!process.env.ODDS_API_KEY;
}

// "sports" | "odds" | "scores" | "events" (+ cle de sport), ou null si le chemin n'est pas permis
function analyserChemin(chemin) {
  const m = /^\/v4\/sports(?:\/([a-z0-9_]{2,60})\/(odds|scores|events))?\/?$/.exec(chemin);
  if (!m) return null;
  return m[1] ? { point: m[2], sport: m[1] } : { point: "sports", sport: null };
}

async function relais(req, res) {
  if (!actif()) return res.status(404).json({ error: "route introuvable" });
  const cible = analyserChemin("/" + (req.params[0] || "").replace(/^\/+/, ""));
  if (!cible || (cible.sport && !CLE_SPORT.test(cible.sport))) return res.status(404).json({ error: "route introuvable" });

  const actifAbo = await Subscription.findActiveForUser(req.user.sub);
  if (!actifAbo) return res.status(402).json({ error: "abonnement actif requis" });

  // Parametres: liste blanche, jamais de cle fournie par le client
  const params = new URLSearchParams();
  for (const k of Object.keys(req.query).sort()) {
    const v = req.query[k];
    if (!PARAMS_PERMIS.has(k) || typeof v !== "string" || !VALEUR_OK.test(v)) return res.status(400).json({ error: "parametre non permis", parametre: PARAMS_PERMIS.has(k) ? k : undefined });
    params.set(k, v);
  }
  const point = cible.point;
  const cleCache = `${req.params[0]}?${params.toString()}`;

  const lim = await apiUsage.limites();
  if (lim.quotaJourUtilisateur && (await apiUsage.utilisationJourUtilisateur(req.user.sub, FOURNISSEUR)) >= lim.quotaJourUtilisateur) {
    await logSecurite("api_quota_atteint", req, { userId: req.user.sub, detail: { portee: "utilisateur" } });
    return res.status(429).json({ error: "plafond journalier atteint", code: "quota_utilisateur" });
  }

  const enCache = cache.get(cleCache);
  if (enCache && enCache.exp > Date.now()) {
    await apiUsage.compter({ userId: req.user.sub, fournisseur: FOURNISSEUR, pointAcces: point, depuisCache: true });
    res.set("X-Cache", "HIT");
    return res.status(enCache.statut).json(enCache.corps);
  }

  if (lim.budgetMensuel && (await apiUsage.utilisationMois(FOURNISSEUR)) >= lim.budgetMensuel) {
    await logSecurite("api_quota_atteint", req, { userId: req.user.sub, detail: { portee: "plateforme" } });
    return res.status(503).json({ error: "budget de donnees du mois atteint, reessaie plus tard", code: "budget_mensuel" });
  }

  const url = `${BASE()}${req.params[0].startsWith("/") ? "" : "/"}${req.params[0]}?${params.toString()}${params.toString() ? "&" : ""}apiKey=${encodeURIComponent(process.env.ODDS_API_KEY)}`;
  let r;
  try {
    r = await fetch(url, { signal: AbortSignal.timeout(10000), headers: { Accept: "application/json" } });
  } catch {
    return res.status(502).json({ error: "fournisseur de cotes injoignable" }); // jamais de detail: l'adresse contient la cle
  }
  await apiUsage.compter({ userId: req.user.sub, fournisseur: FOURNISSEUR, pointAcces: point, depuisCache: false });
  const restant = parseInt(r.headers.get("x-requests-remaining"), 10);
  const utilise = parseInt(r.headers.get("x-requests-used"), 10);
  if (Number.isFinite(restant) || Number.isFinite(utilise)) {
    await apiUsage.enregistrerQuotaFournisseur(FOURNISSEUR, Number.isFinite(restant) ? restant : null, Number.isFinite(utilise) ? utilise : null);
  }
  apiUsage.verifierSeuils(FOURNISSEUR).catch(() => {});

  if (!r.ok) {
    // 401/422/429 du fournisseur: on ne relaie ni le texte ni le statut tels quels
    return res.status(r.status === 429 ? 503 : 502).json({ error: "le fournisseur de cotes a refuse la requete", code: "fournisseur" });
  }
  let corps;
  try {
    corps = await r.json();
  } catch {
    return res.status(502).json({ error: "reponse du fournisseur illisible" });
  }
  if (CACHE_MS() > 0) {
    if (cache.size >= 200) cache.delete(cache.keys().next().value);
    cache.set(cleCache, { exp: Date.now() + CACHE_MS(), statut: 200, corps });
  }
  res.set("X-Cache", "MISS");
  return res.status(200).json(corps);
}

module.exports = { relais, actif, analyserChemin, _viderCache: () => cache.clear() };
