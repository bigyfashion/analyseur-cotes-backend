const db = require("../db");
const User = require("../models/User");
const RefreshToken = require("../models/RefreshToken");
const { logSecurite } = require("../services/securityLog");
const AdminSettings = require("../models/AdminSettings");
const AppSettings = require("../models/AppSettings");
const { isProviderConfigured } = require("../services/payments/registry");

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
    `SELECT u.id, u.email, s.plan_periodicite, s.statut, s.debute_le, s.expire_le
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
  return res.json({ journal });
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

module.exports = {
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
