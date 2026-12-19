const rateLimit = require("express-rate-limit");
const crypto = require("crypto");
const { verifyToken } = require("./auth");
const { logSecurite } = require("../services/securityLog");
const PgStore = require("../services/pgStore");

const QUINZE_MIN = 15 * 60 * 1000;

// Les limites des operations sensibles (connexion, inscription, recuperation, double
// authentification) sont comptees dans Postgres: elles survivent a un redemarrage du serveur et
// sont partagees entre plusieurs instances. Les limites larges (filet general, renouvellement,
// webhooks) restent en memoire: les perdre au redemarrage est sans risque et evite une ecriture
// en base a chaque requete. RATE_LIMIT_STORE=memory force la memoire partout (diagnostic).
const persistant = process.env.NODE_ENV !== "test" && process.env.RATE_LIMIT_STORE !== "memory";

function limiteur(nom, opts, { enBase = false } = {}) {
  return rateLimit({
    windowMs: QUINZE_MIN,
    standardHeaders: true,
    legacyHeaders: false,
    ...(enBase && persistant ? { store: new PgStore(nom) } : {}),
    handler: (req, res, next, options) => {
      logSecurite("trop_de_requetes", req, { detail: { limite: nom, route: req.originalUrl.split("?")[0] } });
      res.status(429).json({ error: "trop de tentatives, reessaie plus tard" });
    },
    ...opts,
  });
}

const empreinteCourriel = (email) =>
  crypto.createHash("sha256").update(String(email || "").toLowerCase().trim()).digest("hex").slice(0, 12);

// Cle "par compte" pour la double authentification: l'identifiant du compte n'est lu que dans un
// jeton intermediaire dont la SIGNATURE est valide. Un jeton falsifie est compte contre l'adresse IP
// de l'appelant, jamais contre le compte vise (sinon n'importe qui pourrait bloquer la connexion d'un administrateur).
const cleMfa = (req) => {
  try {
    const d = verifyToken(req.body && req.body.mfaToken);
    if (d && d.type === "mfa" && d.sub) return "mfa:compte:" + d.sub;
  } catch {
    /* jeton absent, expire ou falsifie */
  }
  return "mfa:ip:" + (req.ip || "?");
};

module.exports = {
  empreinteCourriel,
  // Filet general par adresse IP
  generale: limiteur("generale", { max: 300 }),
  // Connexion: par adresse IP, puis par compte (les echecs seulement), pour freiner aussi
  // les attaques reparties sur plusieurs adresses.
  connexionIp: limiteur("connexion_ip", { max: 10 }, { enBase: true }),
  connexionCompte: limiteur(
    "connexion_compte",
    {
      max: 20,
      skipSuccessfulRequests: true,
      keyGenerator: (req) => "compte:" + empreinteCourriel(req.body && typeof req.body.email === "string" ? req.body.email : ""),
    },
    { enBase: true }
  ),
  // Inscription: peu de comptes par heure et par adresse IP
  inscription: limiteur("inscription", { windowMs: 60 * 60 * 1000, max: 10 }, { enBase: true }),
  renouvellement: limiteur("renouvellement", { max: 60 }),
  // Reinitialisation par jeton proprietaire: par IP (5) et globalement (20 par heure, quelle que soit l'IP)
  setupIp: limiteur("setup_ip", { max: 5 }, { enBase: true }),
  setupGlobal: limiteur("setup_global", { windowMs: 60 * 60 * 1000, max: 20, keyGenerator: () => "global" }, { enBase: true }),
  // Recuperation de compte par courriel: 5 demandes / 15 min par IP, 3 par heure et par courriel
  recuperationIp: limiteur("recuperation_ip", { max: 5 }, { enBase: true }),
  recuperationCourriel: limiteur(
    "recuperation_courriel",
    {
      windowMs: 60 * 60 * 1000,
      max: 3,
      keyGenerator: (req) => "courriel:" + empreinteCourriel(req.body && typeof req.body.email === "string" ? req.body.email : ""),
    },
    { enBase: true }
  ),
  // Verification du courriel (lot K): lien utilise 10 fois / 15 min par IP; renvoi 5 / 15 min par IP et 3 / heure par courriel
  verificationIp: limiteur("verification_ip", { max: 10 }, { enBase: true }),
  renvoiVerificationIp: limiteur("renvoi_verification_ip", { max: 5 }, { enBase: true }),
  renvoiVerificationCourriel: limiteur(
    "renvoi_verification_courriel",
    {
      windowMs: 60 * 60 * 1000,
      max: 3,
      keyGenerator: (req) => "courriel:" + empreinteCourriel(req.body && typeof req.body.email === "string" ? req.body.email : ""),
    },
    { enBase: true }
  ),
  // Utilisation d'un jeton de recuperation: 10 essais / 15 min par IP
  reinitialisationIp: limiteur("reinitialisation_ip", { max: 10 }, { enBase: true }),
  // Double authentification: 10 essais / 15 min par IP et 5 echecs / 15 min par compte
  mfaIp: limiteur("mfa_ip", { max: 10 }, { enBase: true }),
  mfaCompte: limiteur("mfa_compte", { max: 5, skipSuccessfulRequests: true, keyGenerator: cleMfa }, { enBase: true }),
  // Operations de compte connecte (changement de mot de passe, gestion du 2e facteur)
  compteSensible: limiteur("compte_sensible", { max: 10 }, { enBase: true }),
  // Actions d'administration sensibles (changement de role, suspension)
  adminSensible: limiteur("admin_sensible", { max: 30 }, { enBase: true }),
  relaisCotes: limiteur("relais_cotes", { max: 120 }),
  webhooks: limiteur("webhooks", { max: 120 }),
};
