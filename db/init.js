// Applique le schema. Idempotent (CREATE TABLE IF NOT EXISTS, ON CONFLICT DO NOTHING):
// peut etre relance sans risque, et ne touche jamais aux comptes deja enregistres.
const fs = require("fs");
const path = require("path");
const db = require("./index");

async function initSchema() {
  const schema = fs.readFileSync(path.join(__dirname, "schema.sql"), "utf8");
  await db.query(schema);
  console.log("Base Postgres initialisee");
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
