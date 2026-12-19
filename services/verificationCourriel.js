// Verification du courriel a l'inscription (lot K).
// Actif seulement si EMAIL_VERIFICATION_REQUIRED=true ET que le courriel est configure (SMTP): sans courriel
// operationnel, exiger une verification enfermerait tout le monde dehors, donc on reste en mode sans
// verification et le serveur le signale (alerte au demarrage, champ "verificationCourriel" de /health).
// Jetons: 256 bits aleatoires, usage unique, 24 h, seule l'empreinte SHA-256 est stockee.
const crypto = require("crypto");
const db = require("../db");
const User = require("../models/User");
const mailer = require("./mailer");
const { logSecurite } = require("./securityLog");
const { empreinteCourriel } = require("../middleware/limits");

const DUREE_HEURES = 24;
const DELAI_RENVOI_SECONDES = 120;
const MAX_ENVOIS_PAR_JOUR = 5;
const MESSAGE_NEUTRE = "Si l'adresse est valide, un courriel vient d'etre envoye. Ouvre le lien qu'il contient pour terminer l'inscription.";
const sha256 = (t) => crypto.createHash("sha256").update(String(t)).digest("hex");

function demande() {
  return process.env.EMAIL_VERIFICATION_REQUIRED === "true";
}
function active() {
  return demande() && mailer.configure();
}
// "obligatoire" | "inactive" (demandee mais courriel non configure) | "desactivee"
function etat() {
  return active() ? "obligatoire" : demande() ? "inactive" : "desactivee";
}

async function creerJeton(userId) {
  const jeton = crypto.randomBytes(32).toString("base64url");
  await db.query("UPDATE email_verification_tokens SET used_at = horodatage_utc() WHERE user_id = $1 AND used_at IS NULL", [userId]);
  await db.query(
    `INSERT INTO email_verification_tokens (user_id, token_hash, expires_at)
     VALUES ($1, $2, to_char((now() AT TIME ZONE 'UTC') + make_interval(hours => $3), 'YYYY-MM-DD HH24:MI:SS'))`,
    [userId, sha256(jeton), DUREE_HEURES]
  );
  return jeton;
}

// Renvoi controle: au plus un envoi toutes les 2 minutes et 5 par jour et par compte.
async function envoiPermis(userId) {
  const r = await db.get(
    `SELECT count(*)::int AS jour,
            count(*) FILTER (WHERE created_at > to_char((now() AT TIME ZONE 'UTC') - make_interval(secs => $2), 'YYYY-MM-DD HH24:MI:SS'))::int AS recent
     FROM email_verification_tokens
     WHERE user_id = $1 AND created_at > to_char((now() AT TIME ZONE 'UTC') - interval '24 hours', 'YYYY-MM-DD HH24:MI:SS')`,
    [userId, DELAI_RENVOI_SECONDES]
  );
  return r.recent === 0 && r.jour < MAX_ENVOIS_PAR_JOUR;
}

// Travail fait APRES la reponse (202 identique dans tous les cas).
async function traiterInscription(req, email, password) {
  const existant = await User.findByEmail(email);
  if (!existant) {
    let user;
    try {
      user = await User.create(email, password, "abonne", { verifie: false });
    } catch (e) {
      if (e && e.code === "23505") return; // course avec une autre demande: rien a faire
      throw e;
    }
    await logSecurite("inscription_en_attente", req, { userId: user.id, detail: { cible: empreinteCourriel(email) } });
    await mailer.courrielVerification(user.email, await creerJeton(user.id));
    return;
  }
  // Meme temps de calcul que pour un nouveau compte (hachage), sans rien modifier.
  await User.verifierMotDePasse(null, password);
  if (!existant.courriel_verifie_at) {
    // Inscription jamais terminee: le dernier mot de passe saisi remplace le precedent (un tiers qui aurait
    // inscrit cette adresse ne garde pas la main) et un nouveau lien est envoye, si le renvoi est permis.
    if (await envoiPermis(existant.id)) {
      await User.setPassword(existant.id, password);
      await mailer.courrielVerification(existant.email, await creerJeton(existant.id));
    }
    return;
  }
  // Compte deja actif: on previent son proprietaire par courriel (jamais a l'ecran).
  if (await envoiPermis(existant.id)) {
    await db.query("INSERT INTO email_verification_tokens (user_id, token_hash, expires_at, used_at) VALUES ($1, $2, horodatage_utc(), horodatage_utc())", [
      existant.id,
      sha256(crypto.randomBytes(16)),
    ]); // trace du courriel envoye, pour le plafond quotidien
    await mailer.courrielCompteExistant(existant.email);
  }
}

async function renvoyer(req, email) {
  const user = await User.findByEmail(email);
  if (!user || user.courriel_verifie_at || user.statut_compte !== "actif") return;
  if (!(await envoiPermis(user.id))) return;
  await logSecurite("verification_renvoyee", req, { userId: user.id });
  await mailer.courrielVerification(user.email, await creerJeton(user.id));
}

// Consommation atomique du lien. Retourne l'utilisateur verifie, ou null.
async function consommer(jeton) {
  const rec = await db.get(
    "SELECT id, user_id FROM email_verification_tokens WHERE token_hash = $1 AND used_at IS NULL AND expires_at > horodatage_utc()",
    [sha256(jeton)]
  );
  if (!rec) return null;
  const pris = await db.query(
    "UPDATE email_verification_tokens SET used_at = horodatage_utc() WHERE id = $1 AND used_at IS NULL AND expires_at > horodatage_utc()",
    [rec.id]
  );
  if (pris.rowCount !== 1) return null;
  await db.query(
    "UPDATE users SET courriel_verifie_at = horodatage_utc(), courriel_verifie_via = 'lien' WHERE id = $1 AND courriel_verifie_at IS NULL",
    [rec.user_id]
  );
  return User.findById(rec.user_id);
}

module.exports = { active, demande, etat, traiterInscription, renvoyer, consommer, MESSAGE_NEUTRE };
