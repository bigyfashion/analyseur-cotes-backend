// Procedure de secours: desactive la double authentification d'un compte (administrateur qui a perdu
// son telephone ET ses codes de secours). A executer uniquement par le proprietaire, avec acces a la
// base: DATABASE_URL=... node scripts/reset-mfa.js admin@exemple.com
// Coupe toutes les sessions du compte, ecrit une trace dans le journal d'audit.
require("dotenv").config();
const db = require("../db");
const User = require("../models/User");

async function main() {
  const email = process.argv[2];
  if (!email) {
    console.error("Usage: node scripts/reset-mfa.js courriel");
    process.exit(1);
  }
  const user = await User.findByEmail(email);
  if (!user) throw new Error("aucun compte avec ce courriel");
  await db.query("UPDATE users SET mfa_active = 0, mfa_secret_enc = NULL, mfa_dernier_pas = 0, token_version = token_version + 1 WHERE id = $1", [user.id]);
  await db.query("DELETE FROM mfa_recovery_codes WHERE user_id = $1", [user.id]);
  await db.query("DELETE FROM refresh_tokens WHERE user_id = $1", [user.id]);
  await db.query("INSERT INTO admin_audit_log (admin_id, action, detail_json) VALUES ($1, 'mfa_reinitialise_par_script', $2)", [user.id, JSON.stringify({ userId: user.id })]);
  console.log(`Double authentification desactivee pour ${email}. Reconfigure-la des la prochaine connexion.`);
}
main().then(() => db.pool.end()).catch((e) => { console.error(e.message); process.exit(1); });
