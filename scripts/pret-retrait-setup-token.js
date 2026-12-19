// Controle les conditions avant de retirer definitivement SETUP_TOKEN (lot K). Ne modifie rien.
//   node scripts/pret-retrait-setup-token.js
// Conditions: courriel configure; au moins un administrateur actif avec double authentification ET ses codes
// de secours; recuperation par courriel deja utilisee avec succes (evenement recuperation_compte_ok en base);
// un second administrateur (ou un acces direct a la base) pour les cas de secours.
require("dotenv").config();
const db = require("../db");
const mailer = require("../services/mailer");
async function main() {
  const lignes = [];
  const ok = (cond, texte) => lignes.push({ ok: !!cond, texte });
  ok(mailer.configure(), "Courriel configure (SMTP_HOST et MAIL_FROM)");
  const admins = await db.all("SELECT id, mfa_active FROM users WHERE role = 'administrateur' AND statut_compte = 'actif'");
  ok(admins.length >= 1 && admins.every((a) => a.mfa_active === 1), `Tous les administrateurs actifs ont la double authentification (${admins.filter((a) => a.mfa_active === 1).length}/${admins.length})`);
  const codes = await db.get("SELECT count(DISTINCT m.user_id)::int AS n FROM mfa_recovery_codes m JOIN users u ON u.id = m.user_id WHERE u.role = 'administrateur' AND m.used_at IS NULL");
  ok(codes.n >= admins.length && admins.length > 0, "Chaque administrateur a encore des codes de secours non utilises");
  const rec = await db.get("SELECT count(*)::int AS n FROM security_log WHERE event = 'recuperation_compte_ok'");
  ok(rec.n >= 1, "Une recuperation de compte par courriel a deja reussi (essaie-la avec un compte de test)");
  ok(admins.length >= 2, "Au moins deux administrateurs actifs (ou tu sais utiliser scripts/reset-password.js et reset-mfa.js)");
  for (const l of lignes) console.log(`${l.ok ? "OK    " : "A FAIRE"}  ${l.texte}`);
  const pret = lignes.every((l) => l.ok);
  console.log(pret ? "\nPRET: tu peux retirer SETUP_TOKEN de Render (ou definir SETUP_DESACTIVE=true)." : "\nPAS ENCORE: garde SETUP_TOKEN tant que les points ci-dessus ne sont pas OK.");
  process.exitCode = pret ? 0 : 2;
}
main().then(() => db.pool.end()).catch((e) => { console.error("ECHEC:", e.message); process.exit(1); });
