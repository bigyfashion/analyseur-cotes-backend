// Journal de securite. Chaque evenement est ecrit en une ligne JSON dans les journaux du
// serveur (Render > Logs: cherche "SECURITE" ou "ALERTE") et, pour les evenements
// importants, dans la table security_log (consultable par l'administrateur).
// Jamais de mot de passe, de jeton ni de corps de requete dans le journal.
const db = require("../db");
const { alerter } = require("./alerts");
const sink = require("./logSink");

const ENREGISTRES_EN_BASE = new Set([
  "login_echec",
  "login_succes_apres_echecs",
  "jeton_renouvellement_reutilise",
  "setup_reinitialisation_ok",
  "setup_jeton_invalide",
  "setup_non_configure",
  "mot_de_passe_modifie",
  "deconnexion",
  "trop_de_requetes",
  "recuperation_demandee",
  "recuperation_compte_ok",
  "recuperation_jeton_invalide",
  "mot_de_passe_change",
  "mfa_active",
  "mfa_desactive",
  "mfa_echec",
  "mfa_code_secours_utilise",
  "compte_suspendu",
  "compte_reactive",
  "role_modifie",
  "acces_refuse_role",
  "inscription_en_attente",
  "courriel_verifie",
  "verification_renvoyee",
  "verification_jeton_invalide",
  "login_mdp_ancien_format",
  "login_compte_suspendu",
  "coupon_rectifie",
  "api_quota_atteint",
]);

// Duree de conservation du journal en base (jours). 90 par defaut: assez pour retrouver une
// attaque lente ou un incident signale tardivement, sans garder indefiniment des adresses IP
// (donnees personnelles). Modifiable par SECURITY_LOG_RETENTION_DAYS (30 a 365).
function retentionJours() {
  const n = parseInt(process.env.SECURITY_LOG_RETENTION_DAYS || "90", 10);
  return Number.isFinite(n) ? Math.min(365, Math.max(30, n)) : 90;
}

function ipDe(req) {
  return (req && (req.ip || (req.socket && req.socket.remoteAddress))) || null;
}

async function logSecurite(event, req, { userId = null, detail = {} } = {}) {
  const ligne = { t: new Date().toISOString(), niveau: "SECURITE", event, ip: ipDe(req), userId, ...detail };
  console.log(JSON.stringify(ligne));
  sink.envoyer(ligne);
  alerter(event, { userId, ...detail }).catch(() => {});
  if (!ENREGISTRES_EN_BASE.has(event)) return;
  try {
    await db.query("INSERT INTO security_log (event, ip, user_id, detail_json) VALUES ($1, $2, $3, $4)", [
      event,
      ipDe(req),
      userId,
      JSON.stringify(detail),
    ]);
  } catch (e) {
    // Le journal ne doit jamais faire echouer une requete.
    console.error("journal de securite: ecriture impossible:", e.message);
  }
}

// Alerte (ligne "ALERTE" dans les journaux) quand un meme courriel ou une meme adresse IP
// accumule trop d'echecs de connexion en 15 minutes. Compte uniquement, sans rien bloquer.
async function verifierRafaleEchecs(req, emailHash) {
  try {
    const r = await db.get(
      `SELECT count(*)::int AS n FROM security_log
       WHERE event = 'login_echec' AND detail_json LIKE $1
         AND created_at > to_char((now() AT TIME ZONE 'UTC') - interval '15 minutes', 'YYYY-MM-DD HH24:MI:SS')`,
      [`%"cible":"${emailHash}"%`]
    );
    if (r && (r.n === 5 || r.n === 20)) {
      console.warn(JSON.stringify({ t: new Date().toISOString(), niveau: "ALERTE", event: "rafale_echecs_connexion", echecs_15min: r.n, cible: emailHash }));
      alerter("rafale_echecs_connexion", { echecs_15min: r.n, cible: emailHash }).catch(() => {});
    }
  } catch {
    /* sans importance */
  }
}

async function purger() {
  try {
    // Journal de securite: fonction a plancher de 30 jours si elle existe (le compte de l'application n'a
    // alors pas besoin du droit DELETE); sinon suppression directe (anciennes bases).
    try {
      await db.query("SELECT purger_journal_securite($1)", [retentionJours()]);
    } catch (e) {
      if (!/purger_journal_securite/.test(e.message)) throw e;
      await db.query(
        "DELETE FROM security_log WHERE created_at < to_char((now() AT TIME ZONE 'UTC') - make_interval(days => $1), 'YYYY-MM-DD HH24:MI:SS')",
        [retentionJours()]
      );
    }
    await db.query("DELETE FROM refresh_tokens WHERE expires_at < horodatage_utc()");
    await db.query("DELETE FROM rate_limits WHERE reset_at < now() - interval '1 hour'");
    await db.query(
      "DELETE FROM password_reset_tokens WHERE expires_at < to_char((now() AT TIME ZONE 'UTC') - interval '7 days', 'YYYY-MM-DD HH24:MI:SS')"
    );
    // Inscriptions jamais confirmees depuis 7 jours, sans aucune donnee rattachee (seuls les comptes crees
    // en attente de verification sont concernes, jamais les comptes existants ni ceux exiges par le proprietaire).
    await db.query(
      `DELETE FROM email_verification_tokens WHERE user_id IN (
         SELECT id FROM users WHERE courriel_verifie_at IS NULL AND courriel_verifie_via = 'inscription'
           AND created_at < to_char((now() AT TIME ZONE 'UTC') - interval '7 days', 'YYYY-MM-DD HH24:MI:SS')
           AND NOT EXISTS (SELECT 1 FROM subscriptions s WHERE s.user_id = users.id)
           AND NOT EXISTS (SELECT 1 FROM refresh_tokens r WHERE r.user_id = users.id)
           AND NOT EXISTS (SELECT 1 FROM admin_audit_log l WHERE l.admin_id = users.id))`
    );
    await db.query(
      `DELETE FROM users WHERE courriel_verifie_at IS NULL AND courriel_verifie_via = 'inscription'
         AND created_at < to_char((now() AT TIME ZONE 'UTC') - interval '7 days', 'YYYY-MM-DD HH24:MI:SS')
         AND NOT EXISTS (SELECT 1 FROM subscriptions s WHERE s.user_id = users.id)
         AND NOT EXISTS (SELECT 1 FROM refresh_tokens r WHERE r.user_id = users.id)
         AND NOT EXISTS (SELECT 1 FROM admin_audit_log l WHERE l.admin_id = users.id)
         AND NOT EXISTS (SELECT 1 FROM email_verification_tokens t WHERE t.user_id = users.id)
         AND NOT EXISTS (SELECT 1 FROM password_reset_tokens p WHERE p.user_id = users.id)
         AND NOT EXISTS (SELECT 1 FROM mfa_recovery_codes m WHERE m.user_id = users.id)`
    );
    await db.query("DELETE FROM email_verification_tokens WHERE expires_at < to_char((now() AT TIME ZONE 'UTC') - interval '7 days', 'YYYY-MM-DD HH24:MI:SS') AND used_at IS NOT NULL");
  } catch (e) {
    console.error("purge du journal:", e.message);
  }
}

module.exports = { logSecurite, verifierRafaleEchecs, purger, retentionJours };
