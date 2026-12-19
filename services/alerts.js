// Alertes pour les evenements sensibles. Si ALERT_WEBHOOK_URL est definie (adresse https d'un
// webhook Slack, Discord, Teams, Make, Zapier...), chaque evenement important y est envoye en
// JSON, au plus une fois toutes les 5 minutes par type d'evenement (anti-inondation).
// Le message ne contient jamais de mot de passe, de jeton ni de courriel complet.
const DELAI_MS = 5 * 60 * 1000;
const dernier = new Map();

const EVENEMENTS_ALERTE = new Set([
  "jeton_renouvellement_reutilise",
  "setup_reinitialisation_ok",
  "setup_jeton_invalide",
  "rafale_echecs_connexion",
  "compte_suspendu",
  "role_modifie",
  "mfa_desactive",
  "mfa_active",
  "recuperation_compte_ok",
  "courriel_echec",
  "db_privileges_excessifs",
  "db_ssl_non_verifie",
  "api_quota_80",
  "api_quota_100",
  "alerte_test",
  "maintenance_active",
]);

async function alerter(event, detail = {}, { ignorerDelai = false } = {}) {
  if (!EVENEMENTS_ALERTE.has(event)) return false;
  const url = process.env.ALERT_WEBHOOK_URL;
  if (!url || !/^https:\/\//i.test(url)) return false;
  const maintenant = Date.now();
  if (!ignorerDelai && maintenant - (dernier.get(event) || 0) < DELAI_MS) return false;
  dernier.set(event, maintenant);
  const texte = `[ALERTE securite] ${event} ${JSON.stringify(detail).slice(0, 400)}`;
  try {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: texte, content: texte }),
      signal: AbortSignal.timeout(5000),
    });
    return r.ok;
  } catch {
    return false;
  }
}

module.exports = { alerter, EVENEMENTS_ALERTE, _reinitialiserDelais: () => dernier.clear() };
