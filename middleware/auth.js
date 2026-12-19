const jwt = require("jsonwebtoken");
const db = require("../db");
const { logSecurite } = require("../services/securityLog");

const JWT_SECRET = process.env.JWT_SECRET;
const ALGO = "HS256";

// Un secret de signature faible ou absent rend tous les jetons falsifiables: on refuse de demarrer.
// (Les tests automatiques peuvent definir NODE_ENV=test.)
if (process.env.NODE_ENV !== "test" && (!JWT_SECRET || JWT_SECRET.length < 32)) {
  console.error(
    "JWT_SECRET absent ou trop court (32 caracteres minimum). Genere-en un: node -e \"console.log(require('crypto').randomBytes(48).toString('hex'))\""
  );
  process.exit(1);
}

// mfa=1: la session a passe la double authentification (exigee pour les routes d'administration
// d'un compte qui l'a activee).
// rn=1: session "a renouveler" (connexion avec un ancien mot de passe de plus de 72 octets): elle ne
// peut que changer le mot de passe ou se deconnecter.
function signAccessToken(user, mfa = 0, rn = 0) {
  return jwt.sign({ sub: user.id, type: "access", tv: user.token_version, mfa: mfa ? 1 : 0, ...(rn ? { rn: 1 } : {}) }, JWT_SECRET, {
    algorithm: ALGO,
    expiresIn: "15m", // duree de vie courte
  });
}

function signRefreshToken(user, jti, mfa = 0, rn = 0) {
  return jwt.sign({ sub: user.id, type: "refresh", tv: user.token_version, jti, mfa: mfa ? 1 : 0, ...(rn ? { rn: 1 } : {}) }, JWT_SECRET, {
    algorithm: ALGO,
    expiresIn: "7d",
  });
}

// Jeton intermediaire (5 minutes) delivre apres un mot de passe correct, quand le compte exige un
// 2e facteur. Il ne donne acces a aucune route: il ne sert qu'a /auth/mfa/verify.
function signMfaToken(user, rn = 0) {
  return jwt.sign({ sub: user.id, type: "mfa", tv: user.token_version, ...(rn ? { rn: 1 } : {}) }, JWT_SECRET, { algorithm: ALGO, expiresIn: "5m" });
}

function verifyToken(token) {
  return jwt.verify(token, JWT_SECRET, { algorithms: [ALGO] });
}

const ROUTES_SESSION_A_RENOUVELER = new Set(["/api/v1/auth/change-password", "/api/v1/auth/logout"]);

// Verifie le jeton a chaque requete ET relit le compte en base: le role vient de la base
// (un administrateur retrograde perd son acces tout de suite) et un jeton d'une ancienne
// version de session (mot de passe change, deconnexion de partout) est refuse.
async function requireAuth(req, res, next) {
  const header = req.headers.authorization || "";
  const token = header.startsWith("Bearer ") ? header.slice(7) : null;
  if (!token) return res.status(401).json({ error: "authentification requise" });
  let payload;
  try {
    payload = verifyToken(token);
  } catch {
    return res.status(401).json({ error: "jeton invalide ou expire" });
  }
  // Un jeton de renouvellement ne donne pas acces aux routes.
  if (payload.type !== "access") return res.status(401).json({ error: "jeton invalide ou expire" });
  try {
    const user = await db.get(
      "SELECT id, email, role, token_version, statut_compte, mfa_active FROM users WHERE id = $1",
      [payload.sub]
    );
    if (!user || user.token_version !== payload.tv) {
      return res.status(401).json({ error: "jeton invalide ou expire" });
    }
    // Un compte suspendu perd l'acces immediatement, meme avec un jeton encore valide.
    if (user.statut_compte !== "actif") {
      return res.status(403).json({ error: "compte suspendu", code: "compte_suspendu" });
    }
    // Session "a renouveler": seules ces routes sont permises (changer le mot de passe, se deconnecter).
    if (payload.rn === 1 && !ROUTES_SESSION_A_RENOUVELER.has(req.originalUrl.split("?")[0].replace(/\/+$/, ""))) {
      return res.status(403).json({ error: "tu dois d'abord changer ton mot de passe", code: "mot_de_passe_a_renouveler" });
    }
    req.user = { sub: user.id, role: user.role, email: user.email, mfa: payload.mfa === 1, mfaActive: !!user.mfa_active, renouveler: payload.rn === 1 };
    next();
  } catch (e) {
    next(e);
  }
}

function requireRole(...roles) {
  return (req, res, next) => {
    if (!req.user) return res.status(401).json({ error: "authentification requise" });
    if (!roles.includes(req.user.role)) {
      logSecurite("acces_refuse_role", req, { userId: req.user.sub, detail: { route: req.originalUrl.split("?")[0] } });
      return res.status(403).json({ error: "acces refuse pour ce role" });
    }
    next();
  };
}

// Routes d'administration: si le compte a active la double authentification, la session doit l'avoir
// passee. Avec ADMIN_MFA_REQUIRED=true, un administrateur sans 2e facteur n'a plus acces qu'a la
// configuration de son 2e facteur (routes /auth/mfa/*, qui n'utilisent pas ce controle).
function exigerMfaAdmin(req, res, next) {
  if (req.user.mfaActive && !req.user.mfa) {
    return res.status(403).json({ error: "double authentification requise", code: "mfa_requise" });
  }
  if (process.env.ADMIN_MFA_REQUIRED === "true" && !req.user.mfaActive) {
    return res.status(403).json({ error: "active d'abord la double authentification de ton compte", code: "mfa_a_configurer" });
  }
  next();
}

module.exports = { signAccessToken, signRefreshToken, signMfaToken, verifyToken, requireAuth, requireRole, exigerMfaAdmin };
