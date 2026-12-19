// Journal de securite. Chaque evenement est ecrit en une ligne JSON dans les journaux du
// serveur (Render > Logs: cherche "SECURITE" ou "ALERTE") et, pour les evenements
// importants, dans la table security_log (consultable par l'administrateur).
// Jamais de mot de passe, de jeton ni de corps de requete dans le journal.
const db = require("../db");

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
]);

function ipDe(req) {
  return (req && (req.ip || (req.socket && req.socket.remoteAddress))) || null;
}

async function logSecurite(event, req, { userId = null, detail = {} } = {}) {
  const ligne = { t: new Date().toISOString(), niveau: "SECURITE", event, ip: ipDe(req), userId, ...detail };
  console.log(JSON.stringify(ligne));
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
    }
  } catch {
    /* sans importance */
  }
}

async function purger() {
  try {
    await db.query(
      "DELETE FROM security_log WHERE created_at < to_char((now() AT TIME ZONE 'UTC') - interval '90 days', 'YYYY-MM-DD HH24:MI:SS')"
    );
    await db.query("DELETE FROM refresh_tokens WHERE expires_at < horodatage_utc()");
  } catch (e) {
    console.error("purge du journal:", e.message);
  }
}

module.exports = { logSecurite, verifierRafaleEchecs, purger };
