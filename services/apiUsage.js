// Suivi et plafonds de consommation des API tierces (lot M). Les compteurs sont journaliers, par fournisseur,
// par point d'acces et par utilisateur (0 = plateforme). Les plafonds sont modifiables par l'administrateur
// (table app_settings) avec, a defaut, les variables d'environnement. Alertes a 80 % (reglable) et 100 %.
const db = require("../db");
const AppSettings = require("../models/AppSettings");
const { alerter } = require("./alerts");

const entier = (v, defaut) => {
  const n = parseInt(v, 10);
  return Number.isFinite(n) && n >= 0 ? n : defaut;
};

async function limites() {
  return {
    quotaJourUtilisateur: entier(await AppSettings.get("odds_quota_jour_utilisateur"), entier(process.env.ODDS_QUOTA_JOUR_UTILISATEUR, 3000)),
    budgetMensuel: entier(await AppSettings.get("odds_budget_mensuel"), entier(process.env.ODDS_BUDGET_MENSUEL, 450)),
    alertePourcent: Math.min(99, Math.max(1, entier(await AppSettings.get("odds_alerte_pourcent"), 80))),
  };
}

// appels = credits reellement factures par le fournisseur (budget de la plateforme); depuis_cache = requetes servies
// sans debiter de credit (memoire partagee ou appel gratuit /sports, /events). Les deux comptent pour le plafond par utilisateur.
async function compter({ userId, fournisseur, pointAcces, depuisCache, unites = 1 }) {
  await db.query(
    `INSERT INTO api_usage_daily (jour, utilisateur_cle, fournisseur, point_acces, appels, depuis_cache)
     VALUES ((now() AT TIME ZONE 'UTC')::date, $1, $2, $3, $4, $5)
     ON CONFLICT (jour, utilisateur_cle, fournisseur, point_acces)
     DO UPDATE SET appels = api_usage_daily.appels + $4, depuis_cache = api_usage_daily.depuis_cache + $5`,
    [userId || 0, fournisseur, pointAcces, depuisCache ? 0 : unites, depuisCache || unites === 0 ? 1 : 0]
  );
}

// Requetes du jour pour un utilisateur (appels reels + reponses du cache)
async function utilisationJourUtilisateur(userId, fournisseur) {
  const r = await db.get(
    `SELECT COALESCE(sum(appels + depuis_cache), 0)::int AS n FROM api_usage_daily
     WHERE jour = (now() AT TIME ZONE 'UTC')::date AND utilisateur_cle = $1 AND fournisseur = $2`,
    [userId, fournisseur]
  );
  return r.n;
}

// Appels reels au fournisseur depuis le debut du mois (c'est ce qui consomme le quota achete)
async function utilisationMois(fournisseur) {
  const r = await db.get(
    `SELECT COALESCE(sum(appels), 0)::int AS n FROM api_usage_daily
     WHERE jour >= date_trunc('month', now() AT TIME ZONE 'UTC')::date AND fournisseur = $1`,
    [fournisseur]
  );
  return r.n;
}

async function enregistrerQuotaFournisseur(fournisseur, restant, utilise) {
  await db.query(
    `INSERT INTO api_provider_quota (fournisseur, restant, utilise, releve_le) VALUES ($1, $2, $3, horodatage_utc())
     ON CONFLICT (fournisseur) DO UPDATE SET restant = excluded.restant, utilise = excluded.utilise, releve_le = excluded.releve_le`,
    [fournisseur, restant, utilise]
  );
}

// Declenche les alertes de budget apres un appel reel
async function verifierSeuils(fournisseur) {
  const lim = await limites();
  if (!lim.budgetMensuel) return;
  const n = await utilisationMois(fournisseur);
  const pct = (n / lim.budgetMensuel) * 100;
  if (pct >= 100) await alerter("api_quota_100", { fournisseur, appels_mois: n, budget: lim.budgetMensuel });
  else if (pct >= lim.alertePourcent) await alerter("api_quota_80", { fournisseur, appels_mois: n, budget: lim.budgetMensuel, pourcent: Math.round(pct) });
}

async function tableauDeBord(fournisseur = "the-odds-api") {
  const [lim, jours, top, mois, quota] = await Promise.all([
    limites(),
    db.all(
      `SELECT jour::text AS jour, sum(appels)::int AS appels, sum(depuis_cache)::int AS depuis_cache
       FROM api_usage_daily WHERE fournisseur = $1 AND jour > (now() AT TIME ZONE 'UTC')::date - 30
       GROUP BY jour ORDER BY jour DESC`,
      [fournisseur]
    ),
    db.all(
      `SELECT utilisateur_cle AS utilisateur, sum(appels + depuis_cache)::int AS requetes
       FROM api_usage_daily WHERE fournisseur = $1 AND jour = (now() AT TIME ZONE 'UTC')::date
       GROUP BY utilisateur_cle ORDER BY requetes DESC LIMIT 10`,
      [fournisseur]
    ),
    utilisationMois(fournisseur),
    db.get("SELECT restant, utilise, releve_le FROM api_provider_quota WHERE fournisseur = $1", [fournisseur]),
  ]);
  return { fournisseur, limites: lim, appels_mois: mois, jours, top_utilisateurs_aujourdhui: top, quota_fournisseur: quota || null };
}

module.exports = { limites, compter, utilisationJourUtilisateur, utilisationMois, enregistrerQuotaFournisseur, verifierSeuils, tableauDeBord };
