const db = require("../db");

const DUREE_JOURS = { hebdomadaire: 7, mensuelle: 30, trimestrielle: 90 };

const Subscription = {
  async create(userId, periodicite, origine = "paiement") {
    const row = await db.get(
      `INSERT INTO subscriptions (user_id, plan_periodicite, statut, origine) VALUES ($1, $2, 'en_attente', $3)
       RETURNING id`,
      [userId, periodicite, origine]
    );
    return Subscription.findById(row.id);
  },

  async findById(id) {
    return db.get("SELECT * FROM subscriptions WHERE id = $1", [id]);
  },

  async findActiveForUser(userId) {
    return db.get(
      `SELECT * FROM subscriptions
       WHERE user_id = $1 AND statut IN ('actif','annule') AND (expire_le IS NULL OR expire_le > horodatage_utc())
       ORDER BY expire_le DESC NULLS LAST LIMIT 1`,
      [userId]
    );
  },

  // Appele soit apres verification de signature du webhook (origine='paiement'),
  // soit directement a l'inscription en phase "sans paiement" (origine='gratuit_sans_paiement').
  // joursOverride permet a l'inscription gratuite de choisir une duree independante des
  // paliers tarifaires (qui n'ont pas de sens tant qu'aucun paiement n'est preleve).
  async activate(id, joursOverride) {
    const sub = await Subscription.findById(id);
    if (!sub) throw new Error("abonnement introuvable");
    const jours = Math.max(1, Math.floor(Number(joursOverride || DUREE_JOURS[sub.plan_periodicite])));
    await db.query(
      `UPDATE subscriptions
       SET statut = 'actif', debute_le = horodatage_utc(),
           expire_le = to_char((now() AT TIME ZONE 'UTC') + make_interval(days => $1), 'YYYY-MM-DD HH24:MI:SS')
       WHERE id = $2`,
      [jours, id]
    );
    return Subscription.findById(id);
  },

  // Essai accorde par un administrateur: acces complet pour N jours, sans paiement (origine 'essai').
  async accorderEssai(userId, jours) {
    const sub = await Subscription.create(userId, "mensuelle", "essai");
    return Subscription.activate(sub.id, jours);
  },

  // Annulation: l'acces dure jusqu'a la fin de la periode deja couverte (expire_le), puis s'arrete.
  async annuler(id) {
    const r = await db.query("UPDATE subscriptions SET statut = 'annule' WHERE id = $1 AND statut = 'actif'", [id]);
    return r.rowCount === 1;
  },

  // Remboursement: l'acces s'arrete tout de suite.
  async rembourser(id) {
    const r = await db.query("UPDATE subscriptions SET statut = 'rembourse' WHERE id = $1 AND statut IN ('actif','annule','expire')", [id]);
    return r.rowCount === 1;
  },

  async markFailed(id) {
    await db.query(`UPDATE subscriptions SET statut = 'echec_paiement' WHERE id = $1`, [id]);
  },
};

module.exports = Subscription;
