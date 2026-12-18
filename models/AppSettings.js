const db = require("../db");
const AdminSettings = require("./AdminSettings");

const AppSettings = {
  async get(key) {
    const row = await db.get("SELECT value FROM app_settings WHERE key = $1", [key]);
    return row ? row.value : null;
  },

  async paiementRequis() {
    return (await AppSettings.get("paiement_requis")) === "1";
  },

  async set(key, value, adminId) {
    await db.query(
      `INSERT INTO app_settings (key, value, updated_by, updated_at) VALUES ($1, $2, $3, horodatage_utc())
       ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_by = excluded.updated_by, updated_at = horodatage_utc()`,
      [key, value, adminId]
    );
    await AdminSettings.logAction(adminId, "reglage_modifie", { key, value });
  },

  async all() {
    return db.all("SELECT * FROM app_settings ORDER BY key");
  },
};

module.exports = AppSettings;
