// Cree ou promeut un compte administrateur. Usage:
//   node scripts/create-admin.js admin@exemple.com "mot-de-passe-solide"
// A executer uniquement en ligne de commande (jamais via une route HTTP), avec
// DATABASE_URL pointant vers la base Postgres: il n'existe volontairement aucun moyen
// de devenir administrateur depuis l'API.
require("dotenv").config();
const User = require("../models/User");
const db = require("../db");
const { initSchema } = require("../db/init");

async function main() {
  const [, , email, password] = process.argv;
  if (!email || !password) {
    console.error('Usage: node scripts/create-admin.js "email" "mot-de-passe"');
    process.exit(1);
  }
  if (password.length < 10 || Buffer.byteLength(password, "utf8") > 72) {
    console.error("Mot de passe: 10 caracteres minimum et 72 octets maximum.");
    process.exit(1);
  }
  await initSchema();
  let user = await User.findByEmail(email);
  if (user) {
    await db.query("UPDATE users SET role = 'administrateur' WHERE id = $1", [user.id]);
    console.log(`Compte existant ${email} promu administrateur.`);
  } else {
    user = await User.create(email, password, "administrateur");
    console.log(`Compte administrateur cree: ${email} (id ${user.id})`);
  }
}

main()
  .then(() => db.pool.end())
  .catch((err) => {
    console.error(err.message);
    process.exit(1);
  });
