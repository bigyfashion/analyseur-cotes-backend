const db = require("../db");

// Ordre d'affichage d'origine des moyens de paiement (ordre d'insertion du schema).
const ORDRE_MOYENS =
  "array_position(ARRAY['orange_money','mtn_mobile_money','carte_bancaire','paypal'], code)";

const AdminSettings = {
  async listPlans() {
    return db.all("SELECT * FROM subscription_plans ORDER BY id");
  },

  async setPlanPrice(periodicite, prixCents, adminId) {
    await db.query(
      `UPDATE subscription_plans SET prix_cents = $1, updated_by = $2, updated_at = horodatage_utc()
       WHERE periodicite = $3`,
      [prixCents, adminId, periodicite]
    );
    await AdminSettings.logAction(adminId, "tarif_modifie", { periodicite, prixCents });
    return AdminSettings.listPlans();
  },

  async listPaymentMethods() {
    return db.all(`SELECT * FROM payment_methods ORDER BY ${ORDRE_MOYENS}`);
  },

  // "configure" reflete la presence reelle de cles d'API en variables d'environnement
  // (voir services/payments/registry.js) - un administrateur ne peut PAS activer un moyen
  // de paiement dont les cles marchandes ne sont pas presentes, meme s'il le souhaite.
  async setPaymentMethodActive(code, actif, adminId, isConfigured) {
    if (actif && !isConfigured) {
      throw new Error(
        `${code}: aucune cle API marchande detectee en configuration. Impossible d'activer un moyen de paiement non configure.`
      );
    }
    await db.query(
      `UPDATE payment_methods SET actif = $1, configure = $2, updated_by = $3, updated_at = horodatage_utc()
       WHERE code = $4`,
      [actif ? 1 : 0, isConfigured ? 1 : 0, adminId, code]
    );
    await AdminSettings.logAction(adminId, "moyen_paiement_" + (actif ? "active" : "desactive"), { code });
    return AdminSettings.listPaymentMethods();
  },

  async logAction(adminId, action, detail) {
    await db.query(
      "INSERT INTO admin_audit_log (admin_id, action, detail_json) VALUES ($1, $2, $3)",
      [adminId, action, JSON.stringify(detail || {})]
    );
    require("../services/logSink").envoyer({ t: new Date().toISOString(), niveau: "AUDIT", event: action, adminId, ...(detail || {}) });
  },

  async listAuditLog(limit = 100) {
    return db.all("SELECT * FROM admin_audit_log ORDER BY created_at DESC, id DESC LIMIT $1", [limit]);
  },
};

module.exports = AdminSettings;
