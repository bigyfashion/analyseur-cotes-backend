// Applique le schema puis les migrations. Idempotent (CREATE TABLE IF NOT EXISTS, ADD COLUMN IF NOT
// EXISTS, ON CONFLICT DO NOTHING): peut etre relance sans risque, et ne touche jamais aux comptes
// ni aux donnees deja enregistres.
const fs = require("fs");
const path = require("path");
const db = require("./index");

async function initSchema(pool = db) {
  const schema = fs.readFileSync(path.join(__dirname, "schema.sql"), "utf8");
  await pool.query(schema);
  const dossier = path.join(__dirname, "migrations");
  const fichiers = fs.existsSync(dossier) ? fs.readdirSync(dossier).filter((f) => f.endsWith(".sql")).sort() : [];
  for (const f of fichiers) {
    await pool.query(fs.readFileSync(path.join(dossier, f), "utf8"));
  }
  console.log(`Base Postgres initialisee (${fichiers.length} migration(s))`);
}

if (require.main === module) {
  initSchema()
    .then(() => db.pool.end())
    .catch((err) => {
      console.error(err);
      process.exit(1);
    });
}

module.exports = { initSchema };
