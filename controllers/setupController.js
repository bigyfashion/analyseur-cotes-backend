const crypto = require("crypto");
const User = require("../models/User");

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
// courriel ni service externe. Ne change ni le role ni l'abonnement du compte.
async function resetPassword(req, res) {
  if (!process.env.SETUP_TOKEN) {
    return res.status(503).json({ error: "SETUP_TOKEN n'est pas configure sur le serveur" });
  }
  if (!jetonValide(req.headers["x-setup-token"])) {
    return res.status(403).json({ error: "jeton de configuration invalide" });
  }
  const { email, newPassword } = req.body || {};
  if (!email || !newPassword || String(newPassword).length < 10) {
    return res.status(400).json({
      error: "email et nouveau mot de passe requis; mot de passe: 10 caracteres minimum",
    });
  }
  const user = await User.findByEmail(String(email));
  if (!user) return res.status(404).json({ error: "aucun compte avec cet email" });
  await User.setPassword(user.id, String(newPassword));
  console.log(`Mot de passe reinitialise par le jeton de configuration (utilisateur id ${user.id}).`);
  return res.json({ ok: true, email: user.email });
}

module.exports = { resetPassword };
