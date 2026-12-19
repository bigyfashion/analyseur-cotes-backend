require("dotenv").config();
const express = require("express");
const helmet = require("helmet");
const cors = require("cors");

const { initSchema } = require("./db/init");
const apiV1 = require("./routes/api-v1");
const limits = require("./middleware/limits");
const { purger } = require("./services/securityLog");
const mailer = require("./services/mailer");
const { diagnostic } = require("./db/diagnostic");

const VERSION = "26.4.0";
const app = express();
app.set("trust proxy", 1);

// --- Securite de base (alignee OWASP Top 10) ---
app.use(helmet());

// HTTPS impose en production: Render redirige deja le HTTP vers HTTPS avant d'arriver ici;
// cette garde refuse en plus tout acces en clair qui passerait quand meme. Pas de redirection
// (elle dependrait de l'en-tete Host, que l'appelant controle).
app.use((req, res, next) => {
  if (process.env.NODE_ENV === "production" && req.headers["x-forwarded-proto"] !== "https") {
    return res.status(426).json({ error: "HTTPS requis" });
  }
  next();
});

// CORS: seuls les sites listes dans CORS_ORIGIN (separes par des virgules) peuvent appeler
// l'API depuis un navigateur. Sans CORS_ORIGIN, aucun site tiers n'est autorise.
// "*" reste possible mais n'est pas recommande.
const origines = (process.env.CORS_ORIGIN || "")
  .split(",")
  .map((o) => o.trim().replace(/\/+$/, ""))
  .filter(Boolean);
if (origines.includes("*") && process.env.NODE_ENV === "production") {
  console.warn(JSON.stringify({ niveau: "ALERTE", event: "cors_ouvert", message: 'CORS_ORIGIN="*": remplace-le par l\'adresse de ton site.' }));
}
app.use(
  cors({
    origin: origines.includes("*") ? "*" : origines,
    methods: ["GET", "POST", "PUT", "OPTIONS"],
    allowedHeaders: ["Content-Type", "Authorization", "x-setup-token"],
    maxAge: 600,
  })
);

// Limite de debit generale par adresse IP.
app.use(limits.generale);

// Corps JSON: 20 Ko maximum, pas de corps compresse (inflate:false), avec capture du corps
// brut pour verifier la signature HMAC des webhooks de paiement.
app.use(
  express.json({
    limit: "20kb",
    inflate: false,
    verify: (req, res, buf) => {
      req.rawBody = buf.toString("utf8");
    },
  })
);

// Aucune reponse de l'API ne doit etre conservee par un navigateur partage, un proxy ou un cache
// (comptes, abonnements, coupons reserves): reponses marquees "no-store".
app.use("/api", (req, res, next) => {
  res.set("Cache-Control", "no-store");
  res.set("Pragma", "no-cache");
  next();
});

app.use("/api/v1", apiV1);

app.get("/api/v1/health", (req, res) => res.json({ ok: true, version: VERSION, recuperationCourriel: mailer.configure() }));

// Gestionnaire d'erreurs generique: ne jamais renvoyer une stack trace au client.
app.use((err, req, res, next) => {
  if (err && err.type === "entity.parse.failed") return res.status(400).json({ error: "JSON invalide" });
  if (err && err.type === "entity.too.large") return res.status(413).json({ error: "requete trop volumineuse" });
  if (err && err.type === "encoding.unsupported") return res.status(415).json({ error: "encodage non pris en charge" });
  if (err && err.status >= 400 && err.status < 500) return res.status(err.status).json({ error: "requete invalide" });
  console.error(err);
  res.status(500).json({ error: "erreur interne" });
});

const PORT = process.env.PORT || 3001;
if (require.main === module) {
  // Applique le schema a chaque demarrage (idempotent, sans jamais effacer de donnees),
  // puis ouvre le port. Sans base joignable, le service s'arrete avec un message clair.
  const prepare = process.env.SKIP_SCHEMA_INIT === "true" ? require("./db").query("SELECT 1") : initSchema();
  prepare
    .then(async () => {
      await purger();
      setInterval(purger, 6 * 60 * 60 * 1000).unref(); // purge reguliere (journal, compteurs, jetons expires)
      await diagnostic();
      if (!mailer.configure()) {
        console.warn(JSON.stringify({ niveau: "ALERTE", event: "courriel_non_configure", message: "SMTP_HOST/MAIL_FROM absents: la recuperation de compte par courriel est inactive." }));
      }
      app.listen(PORT, () => console.log(`API v1 ${VERSION} sur http://localhost:${PORT}`));
    })
    .catch((err) => {
      console.error("Impossible d'initialiser la base Postgres:", err.message);
      process.exit(1);
    });
}

module.exports = app;
