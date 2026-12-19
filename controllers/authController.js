const User = require("../models/User");
const Subscription = require("../models/Subscription");
const AppSettings = require("../models/AppSettings");
const RefreshToken = require("../models/RefreshToken");
const { signAccessToken, signRefreshToken, signMfaToken, verifyToken } = require("../middleware/auth");
const { logSecurite, verifierRafaleEchecs } = require("../services/securityLog");
const { empreinteCourriel } = require("../middleware/limits");

const DUREE_ACCES_GRATUIT_JOURS = 365; // phase "V26 sans paiement"; ajustable via /admin/settings plus tard

// Emet une paire de jetons et enregistre le jeton de renouvellement cote serveur.
// mfa=1 si la session a passe la double authentification.
async function emettreJetons(user, mfa = 0) {
  const jti = RefreshToken.newJti();
  await RefreshToken.create(jti, user.id, mfa ? 1 : 0);
  return { accessToken: signAccessToken(user, mfa), refreshToken: signRefreshToken(user, jti, mfa) };
}

async function register(req, res) {
  const { email, password } = req.body; // deja valides par le middleware
  if (await User.findByEmail(email)) {
    return res.status(409).json({ error: "un compte existe deja avec cet email" });
  }
  let user;
  try {
    user = await User.create(email, password); // bcrypt applique dans le modele
  } catch (e) {
    if (e && e.code === "23505") return res.status(409).json({ error: "un compte existe deja avec cet email" });
    throw e;
  }

  let subscription = null;
  if (!(await AppSettings.paiementRequis())) {
    // Phase sans paiement: acces accorde immediatement, sans passer par aucune passerelle.
    // origine='gratuit_sans_paiement' garde une trace honnete qu'aucun paiement n'a eu lieu.
    const sub = await Subscription.create(user.id, "mensuelle", "gratuit_sans_paiement");
    subscription = await Subscription.activate(sub.id, DUREE_ACCES_GRATUIT_JOURS);
  }

  return res.status(201).json({
    user: User.toPublic(user),
    subscription,
    ...(await emettreJetons(user)),
  });
}

async function login(req, res) {
  const { email, password } = req.body;
  const user = await User.findByEmail(email);
  // verifyPassword depense le meme temps que le courriel existe ou non.
  if (!(await User.verifyPassword(user, password))) {
    const cible = empreinteCourriel(email);
    await logSecurite("login_echec", req, { userId: user ? user.id : null, detail: { cible } });
    await verifierRafaleEchecs(req, cible);
    // Message identique que l'email existe ou non: n'aide pas a enumerer les comptes
    return res.status(401).json({ error: "identifiants invalides" });
  }
  // Le mot de passe est correct: on peut maintenant dire que le compte est suspendu.
  if (user.statut_compte !== "actif") {
    await logSecurite("login_compte_suspendu", req, { userId: user.id });
    return res.status(403).json({ error: "compte suspendu", code: "compte_suspendu" });
  }
  // Compte avec double authentification: aucun jeton de session avant le 2e facteur.
  if (user.mfa_active) {
    return res.json({ mfaRequired: true, mfaToken: signMfaToken(user) });
  }
  // Phase sans paiement: un compte existant sans abonnement actif (ou expire) recoit l'acces gratuit.
  let subscription = (await Subscription.findActiveForUser(user.id)) || null;
  if (!subscription && !(await AppSettings.paiementRequis())) {
    const sub = await Subscription.create(user.id, "mensuelle", "gratuit_sans_paiement");
    subscription = await Subscription.activate(sub.id, DUREE_ACCES_GRATUIT_JOURS);
  }
  return res.json({
    user: User.toPublic(user),
    subscription,
    ...(await emettreJetons(user)),
  });
}

// Renouvellement avec rotation: chaque jeton de renouvellement ne sert qu'une fois et
// est remplace par un nouveau. Un jeton deja utilise (hors delai de grace de quelques
// secondes pour deux onglets) signale un vol probable: toutes les sessions du compte sont coupees.
async function refresh(req, res) {
  const { refreshToken } = req.body;
  const refuse = () => res.status(401).json({ error: "refreshToken invalide ou expire" });
  let payload;
  try {
    payload = verifyToken(refreshToken);
  } catch {
    return refuse();
  }
  if (payload.type !== "refresh" || !payload.jti) return refuse();

  const rec = await RefreshToken.find(payload.jti);
  if (!rec || rec.expire || rec.user_id !== payload.sub) return refuse();

  const user = await User.findById(payload.sub);
  if (!user || user.token_version !== payload.tv || user.statut_compte !== "actif") return refuse();

  if (rec.used_at) {
    if (!rec.dans_la_grace) {
      await User.bumpTokenVersion(user.id);
      await RefreshToken.revokeAllForUser(user.id);
      await logSecurite("jeton_renouvellement_reutilise", req, { userId: user.id });
    }
    return refuse();
  }
  if (!(await RefreshToken.consume(payload.jti))) return refuse(); // course perdue: quelqu'un l'a pris juste avant

  return res.json(await emettreJetons(user, rec.mfa));
}

// Deconnexion de partout: coupe toutes les sessions du compte (jetons d'acces compris).
async function logout(req, res) {
  await User.bumpTokenVersion(req.user.sub);
  await RefreshToken.revokeAllForUser(req.user.sub);
  await logSecurite("deconnexion", req, { userId: req.user.sub });
  return res.json({ ok: true });
}

module.exports = { register, login, refresh, logout };
