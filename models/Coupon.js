const crypto = require("crypto");
const db = require("../db");

// IMPORTANT (exigence EB section 5 "Integrite du tableau de performance"):
// ce module n'expose delibrement AUCUNE fonction update()/delete() sur les coupons
// ou leurs resultats. Un coupon publie est fige. Le seul ecrit possible apres
// publication est recordResult(), une seule fois (contrainte PRIMARY KEY sur coupon_id).
const Coupon = {
  async publish({ palierCote, coteCombinee, probabiliteCombinee, selections, premierCoupEnvoi }) {
    const now = new Date();
    const kickoff = new Date(premierCoupEnvoi);
    if (kickoff <= now) {
      throw new Error(
        "premier_coup_envoi doit etre dans le futur: un coupon se publie avant le coup d'envoi, jamais apres"
      );
    }
    const selectionsJson = JSON.stringify(selections);
    // Empreinte du contenu publie: permet de prouver apres coup qu'un coupon n'a pas ete modifie
    // (recalcul possible avec Coupon.empreinte). En plus, un declencheur en base interdit tout
    // UPDATE ou DELETE sur les tables coupons et coupon_results.
    const hash = Coupon.empreinte({ palierCote, coteCombinee, probabiliteCombinee, selectionsJson, premierCoupEnvoi });
    const row = await db.get(
      `INSERT INTO coupons (palier_cote, cote_combinee, probabilite_combinee, selections_json, premier_coup_envoi, contenu_hash)
       VALUES ($1, $2, $3, $4, $5, $6) RETURNING id`,
      [palierCote, coteCombinee, probabiliteCombinee, selectionsJson, premierCoupEnvoi, hash]
    );
    return Coupon.findById(row.id);
  },

  empreinte({ palierCote, coteCombinee, probabiliteCombinee, selectionsJson, premierCoupEnvoi }) {
    return crypto
      .createHash("sha256")
      .update(JSON.stringify([palierCote, coteCombinee, probabiliteCombinee, selectionsJson, premierCoupEnvoi]))
      .digest("hex");
  },

  async findById(id) {
    return db.get("SELECT * FROM coupons WHERE id = $1", [id]);
  },

  // Historique complet: gagnes ET perdus, jamais filtre pour "prouver" un taux de reussite
  async listAllWithResults({ limit = 200, offset = 0 } = {}) {
    return db.all(
      `SELECT c.*, r.gagne, r.enregistre_le AS resultat_enregistre_le
       FROM coupons c
       LEFT JOIN coupon_results r ON r.coupon_id = c.id
       ORDER BY c.publie_le DESC, c.id DESC
       LIMIT $1 OFFSET $2`,
      [limit, offset]
    );
  },

  // Enregistrable une seule fois par coupon (PRIMARY KEY coupon_id): un resultat ne se corrige pas.
  async recordResult(couponId, gagne) {
    const existing = await db.get("SELECT * FROM coupon_results WHERE coupon_id = $1", [couponId]);
    if (existing) {
      throw new Error(
        "resultat deja enregistre pour ce coupon: aucune correction a posteriori n'est permise"
      );
    }
    await db.query("INSERT INTO coupon_results (coupon_id, gagne) VALUES ($1, $2)", [
      couponId,
      gagne ? 1 : 0,
    ]);
    return true;
  },

  // ROI et taux de reussite calcules sur TOUTE la periode disponible, jamais sur une selection de jours
  async performanceSummary() {
    const rows = await db.all(
      `SELECT c.cote_combinee, r.gagne
       FROM coupons c JOIN coupon_results r ON r.coupon_id = c.id`
    );
    if (!rows.length) return { total: 0, gagnes: 0, tauxReussite: null, roiParDollarMise: null };
    const gagnes = rows.filter((r) => r.gagne).length;
    // ROI simple: mise de 1$ par coupon, gain = cote si gagne, -1 si perdu
    const roiTotal = rows.reduce(
      (acc, r) => acc + (r.gagne ? r.cote_combinee - 1 : -1),
      0
    );
    return {
      total: rows.length,
      gagnes,
      perdus: rows.length - gagnes,
      tauxReussite: gagnes / rows.length,
      roiParDollarMise: roiTotal / rows.length,
    };
  },
};

module.exports = Coupon;
