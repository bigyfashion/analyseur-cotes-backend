// Remplit une base DEV ou QA avec des donnees FICTIVES (comptes @qa.invalid, coupons et resultats inventes).
// Refuse de s'executer ailleurs: ENVIRONNEMENT doit valoir dev ou qa, la confirmation doit etre donnee, et la base ne doit
// contenir aucun compte dont l'adresse ne se termine pas par @qa.invalid (donc aucune vraie donnee).
//   ENVIRONNEMENT=qa SEED_QA_CONFIRME=oui QA_SEED_PASSWORD='<mot de passe de test, 12 caracteres ou plus>' node scripts/seed-qa.js
require("dotenv").config();
const db = require("../db");
const { initSchema } = require("../db/init");
const User = require("../models/User");
const Subscription = require("../models/Subscription");
const Coupon = require("../models/Coupon");

function arret(m) { console.error("REFUSE: " + m); process.exit(1); }
async function main() {
  if (!["dev", "qa"].includes(process.env.ENVIRONNEMENT)) arret("ENVIRONNEMENT doit valoir dev ou qa (jamais prod).");
  if (process.env.SEED_QA_CONFIRME !== "oui") arret("ajoute SEED_QA_CONFIRME=oui pour confirmer.");
  const pw = process.env.QA_SEED_PASSWORD || "";
  if (pw.length < 12 || Buffer.byteLength(pw, "utf8") > 72) arret("QA_SEED_PASSWORD (12 a 72 octets) est requis.");
  await initSchema();
  const vrais = await db.get("SELECT count(*)::int AS n FROM users WHERE email NOT LIKE '%@qa.invalid'");
  if (vrais.n > 0) arret(`la base contient ${vrais.n} compte(s) qui ne sont pas des comptes de test: ce n'est pas une base QA.`);
  const profils = [
    ["qa-admin@qa.invalid", "administrateur", null],
    ["qa-abonne@qa.invalid", "abonne", "actif"],
    ["qa-essai@qa.invalid", "abonne", "essai"],
    ["qa-annule@qa.invalid", "abonne", "annule"],
    ["qa-rembourse@qa.invalid", "abonne", "rembourse"],
    ["qa-expire@qa.invalid", "abonne", "expire"],
    ["qa-gratuit@qa.invalid", "abonne", null],
    ["qa-suspendu@qa.invalid", "abonne", "suspendu"],
  ];
  for (const [email, role, etat] of profils) {
    let u = await User.findByEmail(email);
    if (!u) u = await User.create(email, pw, role);
    await db.query("UPDATE users SET courriel_verifie_via = 'seed_qa', courriel_verifie_at = now() WHERE id = $1", [u.id]);
    if (etat === "suspendu") await User.setStatut(u.id, "suspendu");
    if (etat && etat !== "suspendu" && !(await db.get("SELECT 1 FROM subscriptions WHERE user_id = $1", [u.id]))) {
      if (etat === "essai") await Subscription.accorderEssai(u.id, 7);
      else {
        const s = await Subscription.create(u.id, "mensuelle", "gratuit_sans_paiement");
        await Subscription.activate(s.id);
        if (etat === "annule") await Subscription.annuler(s.id);
        if (etat === "rembourse") await Subscription.rembourser(s.id);
        if (etat === "expire") await db.query("UPDATE subscriptions SET expire_le = '2020-01-01T00:00:00Z' WHERE id = $1", [s.id]);
      }
    }
  }
  if ((await db.get("SELECT count(*)::int AS n FROM coupons")).n === 0) {
    let graine = 42; const alea = () => (graine = (graine * 1664525 + 1013904223) % 4294967296) / 4294967296;
    for (let i = 0; i < 30; i++) {
      const palier = [4, 5, 10, 20][i % 4], cote = +(palier * (1 + alea() * 0.3)).toFixed(2);
      const c = await Coupon.publish({ palierCote: palier, coteCombinee: cote, probabiliteCombinee: +(1 / cote).toFixed(4),
        selections: [{ match: `Equipe ${i}A vs Equipe ${i}B`, selection: "Victoire", cote: 1.8 }],
        premierCoupEnvoi: new Date(Date.now() + 86400000 * (1 + i)).toISOString() });
      if (i % 5 !== 4) await Coupon.recordResult(c.id, alea() < 0.45);
    }
  }
  console.log("Donnees fictives de test en place (comptes @qa.invalid).");
}
main().then(() => db.pool.end()).catch((e) => { console.error(e); process.exit(1); });
