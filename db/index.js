// Couche modele (acces donnees) - MVC: ce fichier et /models sont la couche M.
// Base Postgres (variable DATABASE_URL). Remplace l'ancien fichier SQLite db/app.db,
// qui etait efface a chaque redeploiement et a chaque reveil du service gratuit Render.
const { Pool } = require("pg");

const connectionString = process.env.DATABASE_URL;
if (!connectionString) {
  throw new Error(
    "DATABASE_URL absent des variables d'environnement. Colle l'adresse de connexion de la base Postgres (voir .env.example)."
  );
}

// SSL: inutile avec l'adresse interne de Render (meme region), obligatoire avec l'adresse
// externe (...render.com). Pour un autre fournisseur, le ?sslmode=require de l'adresse
// s'applique. DATABASE_SSL=true ou false force le choix si besoin.
function sslOption(url) {
  if (process.env.DATABASE_SSL === "true") return { rejectUnauthorized: false };
  if (process.env.DATABASE_SSL === "false") return false;
  try {
    return new URL(url).hostname.endsWith(".render.com") ? { rejectUnauthorized: false } : undefined;
  } catch {
    return undefined;
  }
}

const pool = new Pool({ connectionString, ssl: sslOption(connectionString), max: 5 });

// Une connexion inactive coupee par le serveur ne doit pas faire tomber l'application.
pool.on("error", (err) => console.error("Postgres (connexion inactive):", err.message));

module.exports = {
  pool,
  query: (sql, params = []) => pool.query(sql, params),
  // Toutes les lignes
  all: async (sql, params = []) => (await pool.query(sql, params)).rows,
  // Premiere ligne, ou undefined
  get: async (sql, params = []) => (await pool.query(sql, params)).rows[0],
};
