// Ferme la tolerance de transition des anciens mots de passe de plus de 72 octets (lot K).
// Apres cette commande, un compte qui n'a pas encore change son mot de passe et dont le mot de passe d'origine
// depassait 72 octets devra utiliser "Mot de passe oublie ?" (ou le script de secours reset-password.js).
//   node scripts/cloturer-transition-mdp.js --simuler
//   node scripts/cloturer-transition-mdp.js --confirmer
require("dotenv").config();
const db = require("../db");
async function main() {
  const n = (await db.get("SELECT count(*)::int AS n FROM users WHERE mdp_ancien_format")).n;
  if (!process.argv.includes("--confirmer")) {
    console.log(`Simulation: ${n} compte(s) ont encore la tolerance. Ajoute --confirmer pour la fermer.`);
    return;
  }
  const r = await db.query("UPDATE users SET mdp_ancien_format = FALSE WHERE mdp_ancien_format");
  console.log(`Tolerance fermee pour ${r.rowCount} compte(s).`);
}
main().then(() => db.pool.end()).catch((e) => { console.error("ECHEC:", e.message); process.exit(1); });
