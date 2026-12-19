const rateLimit = require("express-rate-limit");
const crypto = require("crypto");
const { logSecurite } = require("../services/securityLog");

const QUINZE_MIN = 15 * 60 * 1000;

function limiteur(nom, opts) {
  return rateLimit({
    windowMs: QUINZE_MIN,
    standardHeaders: true,
    legacyHeaders: false,
    handler: (req, res, next, options) => {
      logSecurite("trop_de_requetes", req, { detail: { limite: nom, route: req.originalUrl.split("?")[0] } });
      res.status(429).json({ error: "trop de tentatives, reessaie plus tard" });
    },
    ...opts,
  });
}

const empreinteCourriel = (email) =>
  crypto.createHash("sha256").update(String(email || "").toLowerCase().trim()).digest("hex").slice(0, 12);

module.exports = {
  empreinteCourriel,
  // Filet general par adresse IP
  generale: limiteur("generale", { max: 300 }),
  // Connexion: par adresse IP, puis par compte (les echecs seulement), pour freiner aussi
  // les attaques reparties sur plusieurs adresses.
  connexionIp: limiteur("connexion_ip", { max: 10 }),
  connexionCompte: limiteur("connexion_compte", {
    max: 20,
    skipSuccessfulRequests: true,
    keyGenerator: (req) => "compte:" + empreinteCourriel(req.body && typeof req.body.email === "string" ? req.body.email : ""),
  }),
  // Inscription: peu de comptes par heure et par adresse IP
  inscription: limiteur("inscription", { windowMs: 60 * 60 * 1000, max: 10 }),
  renouvellement: limiteur("renouvellement", { max: 60 }),
  // Reinitialisation par jeton: par IP (5) et globalement (20 par heure, quelle que soit l'IP)
  setupIp: limiteur("setup_ip", { max: 5 }),
  setupGlobal: limiteur("setup_global", { windowMs: 60 * 60 * 1000, max: 20, keyGenerator: () => "global" }),
  webhooks: limiteur("webhooks", { max: 120 }),
};
