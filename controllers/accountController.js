// Securite du compte: recuperation par courriel, changement de mot de passe, double authentification.
const crypto = require("crypto");
const db = require("../db");
const User = require("../models/User");
const RefreshToken = require("../models/RefreshToken");
const { signAccessToken, signRefreshToken, signMfaToken, verifyToken } = require("../middleware/auth");
const { logSecurite } = require("../services/securityLog");
const { empreinteCourriel } = require("../middleware/limits");
const totp = require("../services/totp");
const mailer = require("../services/mailer");
const verification = require("../services/verificationCourriel");

const DUREE_RECUPERATION_MIN = 30;
const sha256 = (t) => crypto.createHash("sha256").update(String(t)).digest("hex");

async function emettreJetons(user, mfa, rn = 0) {
  const jti = RefreshToken.newJti();
  await RefreshToken.create(jti, user.id, mfa ? 1 : 0);
  return { accessToken: signAccessToken(user, mfa, rn), refreshToken: signRefreshToken(user, jti, mfa, rn) };
}

// Coupe toutes les sessions du compte (jetons d'acces via token_version, jetons de renouvellement).
async function coupterSessions(userId) {
  await User.bumpTokenVersion(userId);
  await RefreshToken.revokeAllForUser(userId);
}

// ---------------------------------------------------------------------------------------------
// Recuperation de compte: jeton aleatoire (256 bits), a usage unique, valable 30 minutes,
// stocke sous forme d'empreinte SHA-256 seulement. Reponse identique que le compte existe ou non,
// et travail fait apres la reponse, pour que ni le contenu ni le temps ne revelent quoi que ce soit.
// ---------------------------------------------------------------------------------------------
async function forgotPassword(req, res) {
  const { email } = req.body;
  res.json({ ok: true, message: "Si un compte existe avec cette adresse, un courriel de reinitialisation vient d'etre envoye." });
  setImmediate(async () => {
    try {
      const user = await User.findByEmail(email);
      if (!user || user.statut_compte !== "actif") {
        await logSecurite("recuperation_demandee", req, { detail: { cible: empreinteCourriel(email), compte_existe: false } });
        return;
      }
      const jeton = crypto.randomBytes(32).toString("base64url");
      // Un seul jeton valide par compte: les precedents sont invalides.
      await db.query("UPDATE password_reset_tokens SET used_at = horodatage_utc() WHERE user_id = $1 AND used_at IS NULL", [user.id]);
      await db.query(
        `INSERT INTO password_reset_tokens (user_id, token_hash, expires_at)
         VALUES ($1, $2, to_char((now() AT TIME ZONE 'UTC') + make_interval(mins => $3), 'YYYY-MM-DD HH24:MI:SS'))`,
        [user.id, sha256(jeton), DUREE_RECUPERATION_MIN]
      );
      await logSecurite("recuperation_demandee", req, { userId: user.id, detail: { cible: empreinteCourriel(email), compte_existe: true, courriel_configure: mailer.configure() } });
      await mailer.courrielRecuperation(user.email, jeton);
    } catch (e) {
      console.error("recuperation de compte:", e.message);
    }
  });
}

async function resetPasswordAvecJeton(req, res) {
  const { token, newPassword, mfaCode } = req.body;
  const refuse = async () => {
    await logSecurite("recuperation_jeton_invalide", req);
    return res.status(400).json({ error: "lien invalide ou expire, redemande un nouveau lien" });
  };
  const hash = sha256(token);
  const rec = await db.get(
    "SELECT id, user_id FROM password_reset_tokens WHERE token_hash = $1 AND used_at IS NULL AND expires_at > horodatage_utc()",
    [hash]
  );
  if (!rec) return refuse();
  const user = await User.findById(rec.user_id);
  if (!user || user.statut_compte !== "actif") return refuse();

  // Un compte protege par un 2e facteur ne se recupere pas avec le seul courriel: sinon un courriel
  // piege suffirait a prendre un compte administrateur. Le jeton n'est pas consomme tant que le code manque.
  if (user.mfa_active) {
    if (!mfaCode) return res.status(401).json({ error: "code de double authentification requis", mfaRequired: true });
    if (!(await verifierSecondFacteur(user, String(mfaCode)))) {
      await logSecurite("mfa_echec", req, { userId: user.id, detail: { contexte: "recuperation" } });
      return res.status(401).json({ error: "code de double authentification invalide", mfaRequired: true });
    }
  }

  // Consommation atomique: deux requetes simultanees avec le meme jeton, une seule passe.
  const pris = await db.query(
    "UPDATE password_reset_tokens SET used_at = horodatage_utc() WHERE id = $1 AND used_at IS NULL AND expires_at > horodatage_utc()",
    [rec.id]
  );
  if (pris.rowCount !== 1) return refuse();

  await User.setPassword(user.id, newPassword); // augmente token_version
  await RefreshToken.revokeAllForUser(user.id);
  await db.query("UPDATE password_reset_tokens SET used_at = horodatage_utc() WHERE user_id = $1 AND used_at IS NULL", [user.id]);
  // Le lien est arrive dans la boite du proprietaire de l'adresse: le courriel est donc prouve.
  await db.query("UPDATE users SET courriel_verifie_at = horodatage_utc(), courriel_verifie_via = 'lien' WHERE id = $1 AND courriel_verifie_at IS NULL", [user.id]);
  await logSecurite("recuperation_compte_ok", req, { userId: user.id });
  mailer.courrielMotDePasseModifie(user.email).catch(() => {});
  return res.json({ ok: true });
}

// ---------------------------------------------------------------------------------------------
// Changement de mot de passe (compte connecte)
// ---------------------------------------------------------------------------------------------
async function changePassword(req, res) {
  const { currentPassword, newPassword } = req.body;
  const user = await User.findById(req.user.sub);
  // Seule une session "a renouveler" (ancien mot de passe de plus de 72 octets) peut presenter l'ancien
  // mot de passe en entier: la comparaison tronquee a deja eu lieu a la connexion.
  const mdp = await User.verifierMotDePasse(user, currentPassword);
  if (!mdp.ok || (mdp.tronque && !req.user.renouveler)) {
    await logSecurite("login_echec", req, { userId: user.id, detail: { cible: empreinteCourriel(user.email), contexte: "changement_mot_de_passe" } });
    return res.status(401).json({ error: "mot de passe actuel incorrect" });
  }
  if (currentPassword === newPassword) return res.status(400).json({ error: "le nouveau mot de passe doit etre different de l'ancien" });
  await User.setPassword(user.id, newPassword); // coupe toutes les autres sessions
  await RefreshToken.revokeAllForUser(user.id);
  await logSecurite("mot_de_passe_change", req, { userId: user.id });
  mailer.courrielMotDePasseModifie(user.email).catch(() => {});
  // La session courante reste ouverte: nouveaux jetons, meme niveau d'authentification.
  const frais = await User.findById(user.id);
  return res.json({ ok: true, ...(await emettreJetons(frais, req.user.mfa, 0)) });
}

// ---------------------------------------------------------------------------------------------
// Verification du courriel (lot K)
// ---------------------------------------------------------------------------------------------
async function verifierCourriel(req, res) {
  const { token } = req.body;
  const user = await verification.consommer(token);
  if (!user) {
    await logSecurite("verification_jeton_invalide", req);
    return res.status(400).json({ error: "lien invalide ou expire, redemande un nouveau lien" });
  }
  // Acces gratuit de la phase sans paiement, donne maintenant que l'adresse est prouvee.
  await require("./authController").accorderAccesGratuitSiBesoin(user);
  await logSecurite("courriel_verifie", req, { userId: user.id });
  return res.json({ ok: true });
}

// Reponse identique dans tous les cas; l'envoi est controle (2 minutes d'intervalle, 5 par jour).
async function renvoyerVerification(req, res) {
  res.json({ ok: true, message: verification.MESSAGE_NEUTRE });
  if (!verification.active()) return;
  setImmediate(() => verification.renvoyer(req, req.body.email).catch((e) => console.error("renvoi verification:", e.message)));
}

// ---------------------------------------------------------------------------------------------
// Double authentification (TOTP)
// ---------------------------------------------------------------------------------------------
function genererCodesSecours() {
  const codes = [];
  for (let i = 0; i < 8; i++) {
    const brut = totp.base32Encode(crypto.randomBytes(7)).slice(0, 10);
    codes.push(`${brut.slice(0, 5)}-${brut.slice(5)}`);
  }
  return codes;
}
const normaliserCodeSecours = (c) => String(c).toUpperCase().replace(/[^A-Z2-7]/g, "");
// Les nouveaux codes sont enregistres avec une empreinte a cle (HMAC); les anciens (SHA-256 simple) restent acceptes.
const empreintesCode = (norm) => [totp.empreinteCodeSecours(norm), sha256(norm)];

// Verifie un code TOTP (anti-rejeu: un pas deja utilise est refuse) ou un code de secours (usage unique).
async function verifierSecondFacteur(user, code) {
  const propre = code.trim();
  if (/^\d{6}$/.test(propre) && user.mfa_secret_enc) {
    let pas;
    try {
      pas = totp.verifier(totp.dechiffrer(user.mfa_secret_enc), propre);
    } catch {
      return false;
    }
    if (pas === null) return false;
    // Mise a jour atomique: seul un pas strictement plus recent que le dernier accepte passe.
    const r = await db.query("UPDATE users SET mfa_dernier_pas = $1 WHERE id = $2 AND mfa_dernier_pas < $1", [pas, user.id]);
    return r.rowCount === 1;
  }
  const norm = normaliserCodeSecours(propre);
  if (norm.length === 10) {
    const r = await db.query(
      "UPDATE mfa_recovery_codes SET used_at = horodatage_utc() WHERE user_id = $1 AND code_hash = ANY($2) AND used_at IS NULL",
      [user.id, empreintesCode(norm)]
    );
    if (r.rowCount === 1) {
      await logSecurite("mfa_code_secours_utilise", null, { userId: user.id });
      return true;
    }
  }
  return false;
}

async function mfaSetup(req, res) {
  const user = await User.findById(req.user.sub);
  if (user.mfa_active) return res.status(409).json({ error: "la double authentification est deja active" });
  const secret = totp.genererSecret();
  await db.query("UPDATE users SET mfa_secret_enc = $1, mfa_dernier_pas = 0 WHERE id = $2", [totp.chiffrer(secret), user.id]);
  return res.json({ secret, otpauthUri: totp.uriOtpauth(secret, user.email) });
}

async function mfaActivate(req, res) {
  const { code } = req.body;
  const user = await User.findById(req.user.sub);
  if (user.mfa_active) return res.status(409).json({ error: "la double authentification est deja active" });
  if (!user.mfa_secret_enc) return res.status(400).json({ error: "lance d'abord la configuration" });
  let pas = null;
  try {
    pas = totp.verifier(totp.dechiffrer(user.mfa_secret_enc), String(code));
  } catch {
    pas = null;
  }
  if (pas === null) {
    await logSecurite("mfa_echec", req, { userId: user.id, detail: { contexte: "activation" } });
    return res.status(400).json({ error: "code invalide: verifie l'heure de ton telephone et reessaie" });
  }
  const codes = genererCodesSecours();
  await db.query("DELETE FROM mfa_recovery_codes WHERE user_id = $1", [user.id]);
  for (const c of codes) {
    await db.query("INSERT INTO mfa_recovery_codes (user_id, code_hash) VALUES ($1, $2)", [user.id, totp.empreinteCodeSecours(normaliserCodeSecours(c))]);
  }
  await db.query("UPDATE users SET mfa_active = 1, mfa_dernier_pas = $1 WHERE id = $2", [pas, user.id]);
  await coupterSessions(user.id); // les autres sessions n'ont pas passe le 2e facteur
  await logSecurite("mfa_active", req, { userId: user.id });
  mailer.courrielMfa(user.email, true).catch(() => {});
  const frais = await User.findById(user.id);
  return res.json({ ok: true, codesSecours: codes, ...(await emettreJetons(frais, 1)) });
}

async function mfaVerify(req, res) {
  const { mfaToken, code } = req.body;
  const refuse = () => res.status(401).json({ error: "code invalide ou session expiree" });
  let payload;
  try {
    payload = verifyToken(mfaToken);
  } catch {
    return refuse();
  }
  if (payload.type !== "mfa") return refuse();
  const user = await User.findById(payload.sub);
  if (!user || user.token_version !== payload.tv || !user.mfa_active) return refuse();
  if (user.statut_compte !== "actif") return res.status(403).json({ error: "compte suspendu", code: "compte_suspendu" });
  if (!(await verifierSecondFacteur(user, String(code)))) {
    await logSecurite("mfa_echec", req, { userId: user.id, detail: { contexte: "connexion" } });
    return refuse();
  }
  const rn = payload.rn === 1 ? 1 : 0;
  return res.json({ user: User.toPublic(user), ...(rn ? { motDePasseARenouveler: true } : {}), ...(await emettreJetons(user, 1, rn)) });
}

async function mfaDisable(req, res) {
  const { password, code } = req.body;
  const user = await User.findById(req.user.sub);
  if (!user.mfa_active) return res.status(409).json({ error: "la double authentification n'est pas active" });
  if (!(await User.verifyPassword(user, password))) return res.status(401).json({ error: "mot de passe incorrect" });
  if (!(await verifierSecondFacteur(user, String(code)))) {
    await logSecurite("mfa_echec", req, { userId: user.id, detail: { contexte: "desactivation" } });
    return res.status(401).json({ error: "code invalide" });
  }
  await db.query("UPDATE users SET mfa_active = 0, mfa_secret_enc = NULL, mfa_dernier_pas = 0 WHERE id = $1", [user.id]);
  await db.query("DELETE FROM mfa_recovery_codes WHERE user_id = $1", [user.id]);
  await coupterSessions(user.id);
  await logSecurite("mfa_desactive", req, { userId: user.id });
  mailer.courrielMfa(user.email, false).catch(() => {});
  const frais = await User.findById(user.id);
  return res.json({ ok: true, ...(await emettreJetons(frais, 0)) });
}

module.exports = {
  forgotPassword,
  resetPasswordAvecJeton,
  changePassword,
  mfaSetup,
  mfaActivate,
  mfaVerify,
  mfaDisable,
  verifierCourriel,
  renvoyerVerification,
  emettreJetons,
};
