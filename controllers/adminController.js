const db = require("../db");
const User = require("../models/User");
const RefreshToken = require("../models/RefreshToken");
const { logSecurite } = require("../services/securityLog");
const AdminSettings = require("../models/AdminSettings");
const AppSettings = require("../models/AppSettings");
const { isProviderConfigured } = require("../services/payments/registry");
const Subscription = require("../models/Subscription");
const Coupon = require("../models/Coupon");
const apiUsage = require("../services/apiUsage");
const { alerter } = require("../services/alerts");

async function listPlans(req, res) {
  return res.json({ plans: await AdminSettings.listPlans() });
}

async function setPlanPrice(req, res) {
  const { periodicite, prixCents } = req.body; // valides par la route
  const plans = await AdminSettings.setPlanPrice(periodicite, prixCents, req.user.sub);
  return res.json({ plans });
}

async function listPaymentMethods(req, res) {
  const methods = (await AdminSettings.listPaymentMethods()).map((m) => ({
    ...m,
    configureReellement: isProviderConfigured(m.code), // verite terrain, pas seulement la colonne DB
  }));
  return res.json({ methods });
}

async function setPaymentMethodActive(req, res) {
  const { code, actif } = req.body;
  try {
    const configured = isProviderConfigured(code);
    const methods = await AdminSettings.setPaymentMethodActive(code, actif, req.user.sub, configured);
    return res.json({ methods });
  } catch (e) {
    return res.status(400).json({ error: e.message });
  }
}

async function listSubscribers(req, res) {
  const rows = await db.all(
    `SELECT u.id, u.email, s.id AS subscription_id, s.plan_periodicite, s.statut, s.debute_le, s.expire_le
     FROM users u JOIN subscriptions s ON s.user_id = u.id
     ORDER BY s.created_at DESC, s.id DESC LIMIT 200`
  );
  return res.json({ abonnes: rows });
}

async function auditLog(req, res) {
  return res.json({ journal: await AdminSettings.listAuditLog() });
}

async function securityLog(req, res) {
  const journal = await db.all("SELECT * FROM security_log ORDER BY id DESC LIMIT 200");
  // etat de l'envoi externe: actif ou non, evenements en attente, envoyes, perdus (service injoignable)
  return res.json({ journal, journalExterne: require("../services/logSink").etat() });
}

async function getSettings(req, res) {
  return res.json({ paiementRequis: await AppSettings.paiementRequis() });
}

// Reactiver le paiement plus tard (une fois un fournisseur reellement approuve) se fait
// ici, sans toucher au code ni redeployer: PUT { paiementRequis: true }.
async function setSettings(req, res) {
  const { paiementRequis } = req.body; // booleen valide par la route
  await AppSettings.set("paiement_requis", paiementRequis ? "1" : "0", req.user.sub);
  return res.json({ paiementRequis });
}

async function listUsers(req, res) {
  return res.json({ utilisateurs: await User.listerPourAdmin() });
}

// Retrograder ou suspendre un compte prend effet tout de suite: le role est relu en base a chaque
// requete, et les sessions du compte sont en plus coupees (jetons d'acces et de renouvellement).
async function setUserRole(req, res) {
  const id = parseInt(req.params.id, 10);
  const { role } = req.body;
  const cible = await User.findById(id);
  if (!cible) return res.status(404).json({ error: "compte introuvable" });
  if (id === req.user.sub) return res.status(400).json({ error: "tu ne peux pas modifier ton propre role" });
  if (cible.role === "administrateur" && role !== "administrateur" && (await User.compterAdminsActifs(id)) < 1) {
    return res.status(400).json({ error: "il doit rester au moins un administrateur actif" });
  }
  if (cible.role === role) return res.json({ ok: true, inchange: true });
  await User.setRole(id, role);
  await RefreshToken.revokeAllForUser(id);
  await db.query("INSERT INTO admin_audit_log (admin_id, action, detail_json) VALUES ($1, $2, $3)", [
    req.user.sub, "role_modifie", JSON.stringify({ userId: id, de: cible.role, vers: role }),
  ]);
  await logSecurite("role_modifie", req, { userId: req.user.sub, detail: { cibleId: id, de: cible.role, vers: role } });
  return res.json({ ok: true });
}

async function setUserStatus(req, res) {
  const id = parseInt(req.params.id, 10);
  const { statut } = req.body;
  const cible = await User.findById(id);
  if (!cible) return res.status(404).json({ error: "compte introuvable" });
  if (id === req.user.sub) return res.status(400).json({ error: "tu ne peux pas suspendre ton propre compte" });
  if (statut === "suspendu" && cible.role === "administrateur" && (await User.compterAdminsActifs(id)) < 1) {
    return res.status(400).json({ error: "il doit rester au moins un administrateur actif" });
  }
  if (cible.statut_compte === statut) return res.json({ ok: true, inchange: true });
  await User.setStatut(id, statut);
  await RefreshToken.revokeAllForUser(id);
  const action = statut === "suspendu" ? "compte_suspendu" : "compte_reactive";
  await db.query("INSERT INTO admin_audit_log (admin_id, action, detail_json) VALUES ($1, $2, $3)", [
    req.user.sub, action, JSON.stringify({ userId: id }),
  ]);
  await logSecurite(action, req, { userId: req.user.sub, detail: { cibleId: id } });
  return res.json({ ok: true });
}

const audit = (adminId, action, detail) => AdminSettings.logAction(adminId, action, detail);

// Profils d'abonnement (lot M): essai, annulation, remboursement. Chaque action est tracee.
async function accorderEssai(req, res) {
  const id = parseInt(req.params.id, 10);
  const { jours } = req.body;
  const cible = await User.findById(id);
  if (!cible) return res.status(404).json({ error: "compte introuvable" });
  const sub = await Subscription.accorderEssai(id, jours);
  await audit(req.user.sub, "essai_accorde", { userId: id, jours, subscriptionId: sub.id });
  return res.status(201).json({ subscription: sub });
}

async function annulerAbonnement(req, res) {
  const id = parseInt(req.params.id, 10);
  const sub = await Subscription.findById(id);
  if (!sub) return res.status(404).json({ error: "abonnement introuvable" });
  if (!(await Subscription.annuler(id))) return res.status(409).json({ error: "seul un abonnement actif peut etre annule" });
  await audit(req.user.sub, "abonnement_annule", { subscriptionId: id, userId: sub.user_id });
  return res.json({ ok: true, accesJusquau: sub.expire_le });
}

async function rembourserAbonnement(req, res) {
  const id = parseInt(req.params.id, 10);
  const sub = await Subscription.findById(id);
  if (!sub) return res.status(404).json({ error: "abonnement introuvable" });
  if (!(await Subscription.rembourser(id))) return res.status(409).json({ error: "cet abonnement ne peut pas etre rembourse dans son etat actuel" });
  await audit(req.user.sub, "abonnement_rembourse", { subscriptionId: id, userId: sub.user_id });
  return res.json({ ok: true });
}

// Rectification d'un resultat: ajoute une ligne (le resultat initial reste intact).
async function rectifierResultat(req, res) {
  const couponId = parseInt(req.params.id, 10);
  try {
    const ligne = await Coupon.rectifier(couponId, req.body.gagne, req.body.motif, req.user.sub);
    await audit(req.user.sub, "coupon_rectifie", { couponId, de: ligne.ancien_gagne, vers: ligne.nouveau_gagne, motif: req.body.motif, empreinte: ligne.empreinte });
    await logSecurite("coupon_rectifie", req, { userId: req.user.sub, detail: { couponId } });
    return res.status(201).json({ rectification: ligne });
  } catch (e) {
    if (e.statut) return res.status(e.statut).json({ error: e.message });
    throw e;
  }
}

async function traceCoupon(req, res) {
  const t = await Coupon.trace(parseInt(req.params.id, 10));
  if (!t) return res.status(404).json({ error: "coupon introuvable" });
  return res.json(t);
}

async function usageApi(req, res) {
  return res.json(await apiUsage.tableauDeBord());
}

async function setLimitesApi(req, res) {
  const { quotaJourUtilisateur, budgetMensuel, alertePourcent } = req.body;
  if (quotaJourUtilisateur !== undefined) await AppSettings.set("odds_quota_jour_utilisateur", String(quotaJourUtilisateur), req.user.sub);
  if (budgetMensuel !== undefined) await AppSettings.set("odds_budget_mensuel", String(budgetMensuel), req.user.sub);
  if (alertePourcent !== undefined) await AppSettings.set("odds_alerte_pourcent", String(alertePourcent), req.user.sub);
  return res.json({ limites: await apiUsage.limites() });
}

// Envoie une alerte de test au webhook configure (au plus une par minute), pour verifier la chaine d'alertes.
let dernierTest = 0;
async function testerAlerte(req, res) {
  if (Date.now() - dernierTest < 60000) return res.status(429).json({ error: "un test par minute au maximum" });
  dernierTest = Date.now();
  const configure = !!(process.env.ALERT_WEBHOOK_URL && /^https:\/\//i.test(process.env.ALERT_WEBHOOK_URL));
  const envoye = configure ? await alerter("alerte_test", { par: req.user.sub }, { ignorerDelai: true }) : false;
  await audit(req.user.sub, "alerte_testee", { configure, envoye });
  return res.json({ webhookConfigure: configure, envoye });
}

module.exports = {
  accorderEssai,
  annulerAbonnement,
  rembourserAbonnement,
  rectifierResultat,
  traceCoupon,
  usageApi,
  setLimitesApi,
  testerAlerte,
  listUsers,
  setUserRole,
  setUserStatus,
  listPlans,
  setPlanPrice,
  listPaymentMethods,
  setPaymentMethodActive,
  listSubscribers,
  auditLog,
  securityLog,
  getSettings,
  setSettings,
};
