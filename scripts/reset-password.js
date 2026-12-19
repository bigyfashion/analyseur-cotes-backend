// Procedure de secours: definit un nouveau mot de passe pour un compte (par exemple l'administrateur
// qui n'a plus acces a son courriel). Le mot de passe se lit dans la variable NEW_PASSWORD pour ne
// pas apparaitre dans l'historique du terminal ni dans les listes de processus:
//   NEW_PASSWORD='...' DATABASE_URL=... node scripts/reset-password.js admin@exemple.com
require("dotenv").config();
const db = require("../db");
const User = require("../models/User");
const RefreshToken = require("../models/RefreshToken");

async function main() {
  const email = process.argv[2];
  const pw = process.env.NEW_PASSWORD;
  if (!email || !pw) {
    console.error("Usage: NEW_PASSWORD='...' node scripts/reset-password.js courriel");
    process.exit(1);
  }
  if (pw.length < 10 || Buffer.byteLength(pw, "utf8") > 72) throw new Error("mot de passe: 10 caracteres minimum et 72 octets maximum");
  const user = await User.findByEmail(email);
  if (!user) throw new Error("aucun compte avec ce courriel");
  await User.setPassword(user.id, pw);
  await RefreshToken.revokeAllForUser(user.id);
  await db.query("INSERT INTO admin_audit_log (admin_id, action, detail_json) VALUES ($1, 'mot_de_passe_reinitialise_par_script', $2)", [user.id, JSON.stringify({ userId: user.id })]);
  console.log(`Mot de passe de ${email} remplace; toutes ses sessions sont coupees.`);
}
main().then(() => db.pool.end()).catch((e) => { console.error(e.message); process.exit(1); });
