const crypto = require("crypto");
const User = require("../models/User");
const RefreshToken = require("../models/RefreshToken");
const { logSecurite } = require("../services/securityLog");
const mailer = require("../services/mailer");

if (process.env.SETUP_TOKEN && process.env.SETUP_TOKEN.length < 32) {
  console.warn(
    JSON.stringify({
      niveau: "ALERTE",
      event: "setup_token_trop_court",
      message: "SETUP_TOKEN fait moins de 32 caracteres: remplace-le par une valeur aleatoire longue (voir .env.example).",
    })
  );
}

// Compare le jeton recu au SETUP_TOKEN en temps constant (les deux sont haches d'abord
// pour avoir la meme longueur), afin de ne rien reveler du jeton par le temps de reponse.
function jetonValide(recu) {
  const attendu = process.env.SETUP_TOKEN;
  if (!attendu || !recu) return false;
  const a = crypto.createHash("sha256").update(String(recu)).digest();
  const b = crypto.createHash("sha256").update(attendu).digest();
  return crypto.timingSafeEqual(a, b);
}

// Reinitialisation d'un mot de passe par le proprietaire de l'application.
// Protegee par l'en-tete x-setup-token (variable SETUP_TOKEN sur l'hebergeur), sans
// courriel ni service externe. Ne change ni le role ni l'abonnement du compte, mais coupe
// toutes les sessions deja ouvertes sur ce compte. Chaque usage est journalise.
async function resetPassword(req, res) {
  // Retrait definitif du SETUP_TOKEN (voir docs/AUTHENTIFICATION.md): la route disparait.
  if (process.env.SETUP_DESACTIVE === "true") {
    return res.status(404).json({ error: "route introuvable" });
  }
  if (!process.env.SETUP_TOKEN) {
    await logSecurite("setup_non_configure", req);
    return res.status(503).json({ error: "SETUP_TOKEN n'est pas configure sur le serveur" });
  }
  if (!jetonValide(req.headers["x-setup-token"])) {
    await logSecurite("setup_jeton_invalide", req);
    return res.status(403).json({ error: "jeton de configuration invalide" });
  }
  const { email, newPassword } = req.body;
  const user = await User.findByEmail(email);
  if (!user) {
    await logSecurite("setup_reinitialisation_echec", req, { detail: { raison: "compte_inconnu" } });
    return res.status(404).json({ error: "aucun compte avec cet email" });
  }
  await User.setPassword(user.id, newPassword); // augmente aussi token_version
  await RefreshToken.revokeAllForUser(user.id);
  await logSecurite("setup_reinitialisation_ok", req, { userId: user.id });
  mailer.courrielMotDePasseModifie(user.email).catch(() => {});
  return res.json({ ok: true, email: user.email });
}

module.exports = { resetPassword };
