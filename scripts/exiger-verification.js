// Transition des comptes EXISTANTS vers la verification du courriel (lot K).
// Par defaut tous les comptes existants sont repris comme "verifies" (courriel_verifie_via = 'ancien_compte'):
// ils se sont deja connectes, rien ne change pour eux. Ce script permet ensuite au proprietaire d'EXIGER la
// verification, par vagues, une fois le courriel (SMTP) valide:
//   node scripts/exiger-verification.js --simuler                    (compte seulement)
//   node scripts/exiger-verification.js --depuis-jours 30            (comptes crees il y a moins de 30 jours)
//   node scripts/exiger-verification.js --tous
// Les administrateurs ne sont JAMAIS concernes. Les comptes visés ne sont pas supprimes: a leur prochaine connexion
// (mot de passe correct) ils recoivent "courriel_non_verifie" et peuvent demander un lien (renvoi controle).
// Annulation: node scripts/exiger-verification.js --annuler   (les remet "verifies")
require("dotenv").config();
const db = require("../db");

const args = process.argv.slice(2);
const aide = () => {
  console.error("Usage: node scripts/exiger-verification.js --simuler | --depuis-jours N | --tous | --annuler");
  process.exit(1);
};

async function main() {
  const simuler = args.includes("--simuler");
  const tous = args.includes("--tous");
  const i = args.indexOf("--depuis-jours");
  const jours = i >= 0 ? parseInt(args[i + 1], 10) : null;
  if (args.includes("--annuler")) {
    const r = await db.query("UPDATE users SET courriel_verifie_at = horodatage_utc(), courriel_verifie_via = 'ancien_compte' WHERE courriel_verifie_via = 'transition'");
    console.log(`Annule: ${r.rowCount} compte(s) remis comme verifies.`);
    return;
  }
  if (!simuler && !tous && !(jours > 0)) aide();
  const filtre = `role <> 'administrateur' AND courriel_verifie_at IS NOT NULL AND courriel_verifie_via = 'ancien_compte'` + (jours > 0 ? ` AND created_at > to_char((now() AT TIME ZONE 'UTC') - make_interval(days => ${jours}), 'YYYY-MM-DD HH24:MI:SS')` : "");
  const n = (await db.get(`SELECT count(*)::int AS n FROM users WHERE ${filtre}`)).n;
  if (simuler) {
    console.log(`Simulation: ${n} compte(s) devraient re-verifier leur courriel.`);
    return;
  }
  const r = await db.query(`UPDATE users SET courriel_verifie_at = NULL, courriel_verifie_via = 'transition' WHERE ${filtre}`);
  console.log(`${r.rowCount} compte(s) devront verifier leur courriel a la prochaine connexion (EMAIL_VERIFICATION_REQUIRED=true et SMTP configure).`);
}
main().then(() => db.pool.end()).catch((e) => { console.error("ECHEC:", e.message); process.exit(1); });
