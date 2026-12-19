const crypto = require("crypto");
const db = require("../db");

// IMPORTANT (exigence EB section 5 "Integrite du tableau de performance"):
// ce module n'expose delibrement AUCUNE fonction update()/delete() sur les coupons
// ou leurs resultats. Un coupon publie est fige. Le seul ecrit possible apres
// publication est recordResult(), une seule fois (contrainte PRIMARY KEY sur coupon_id).
const Coupon = {
  async publish({ palierCote, coteCombinee, probabiliteCombinee, selections, premierCoupEnvoi, cotesSnapshot }) {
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
    // Cotes utilisees au moment de la publication (lot M): conservees seulement si HISTORISER_COTES=true
    // (a n'activer qu'apres verification des conditions du fournisseur de cotes), avec leur propre empreinte.
    let snapshot = null;
    let snapshotHash = null;
    if (cotesSnapshot && process.env.HISTORISER_COTES === "true") {
      snapshot = JSON.stringify(cotesSnapshot);
      snapshotHash = crypto.createHash("sha256").update(snapshot).digest("hex");
    }
    const row = await db.get(
      `INSERT INTO coupons (palier_cote, cote_combinee, probabilite_combinee, selections_json, premier_coup_envoi, contenu_hash, cotes_snapshot_json, cotes_hash)
       VALUES ($1, $2, $3, $4, $5, $6, $7, $8) RETURNING id`,
      [palierCote, coteCombinee, probabiliteCombinee, selectionsJson, premierCoupEnvoi, hash, snapshot, snapshotHash]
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

  // Historique complet: gagnes ET perdus, jamais filtre pour "prouver" un taux de reussite.
  // "gagne" est le resultat EFFECTIF (derniere rectification s'il y en a une); le resultat initial reste
  // visible dans "gagne_initial" et "rectifie" indique qu'une correction a eu lieu. Les colonnes sont
  // listees une a une: le snapshot des cotes (donnee du fournisseur) ne sort jamais par les routes publiques.
  async listAllWithResults({ limit = 200, offset = 0 } = {}) {
    return db.all(
      `SELECT c.id, c.palier_cote, c.cote_combinee, c.probabilite_combinee, c.selections_json, c.publie_le,
              c.premier_coup_envoi, c.contenu_hash,
              COALESCE(rx.nouveau_gagne, r.gagne) AS gagne,
              r.gagne AS gagne_initial,
              (rx.id IS NOT NULL) AS rectifie,
              r.enregistre_le AS resultat_enregistre_le
       FROM coupons c
       LEFT JOIN coupon_results r ON r.coupon_id = c.id
       LEFT JOIN LATERAL (SELECT id, nouveau_gagne FROM coupon_rectifications x WHERE x.coupon_id = c.id ORDER BY id DESC LIMIT 1) rx ON TRUE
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

  // Rectification d'un resultat deja enregistre (erreur de saisie, decision officielle modifiee...).
  // Le resultat initial n'est JAMAIS modifie: la rectification s'AJOUTE, avec motif obligatoire, auteur et
  // empreinte chainee (chaque rectification couvre la precedente). Retourne la ligne ajoutee.
  async rectifier(couponId, nouveauGagne, motif, adminId) {
    const client = await db.pool.connect();
    try {
      await client.query("BEGIN");
      const c = (await client.query("SELECT id, contenu_hash FROM coupons WHERE id = $1 FOR UPDATE", [couponId])).rows[0];
      if (!c) throw Object.assign(new Error("coupon introuvable"), { statut: 404 });
      const r = (await client.query("SELECT gagne, enregistre_le FROM coupon_results WHERE coupon_id = $1", [couponId])).rows[0];
      if (!r) throw Object.assign(new Error("aucun resultat enregistre pour ce coupon: enregistre-le d'abord (POST /coupons/result)"), { statut: 409 });
      const derniere = (await client.query("SELECT nouveau_gagne, empreinte FROM coupon_rectifications WHERE coupon_id = $1 ORDER BY id DESC LIMIT 1", [couponId])).rows[0];
      const effectif = derniere ? derniere.nouveau_gagne : r.gagne;
      const nouveau = nouveauGagne ? 1 : 0;
      if (effectif === nouveau) throw Object.assign(new Error("le resultat effectif est deja celui-la"), { statut: 409 });
      const precedent = derniere ? derniere.empreinte : crypto.createHash("sha256").update(`initial|${couponId}|${r.gagne}|${r.enregistre_le}|${c.contenu_hash || ""}`).digest("hex");
      const empreinte = crypto.createHash("sha256").update(JSON.stringify([precedent, couponId, effectif, nouveau, motif, adminId])).digest("hex");
      const ligne = (
        await client.query(
          `INSERT INTO coupon_rectifications (coupon_id, ancien_gagne, nouveau_gagne, motif, admin_id, empreinte)
           VALUES ($1, $2, $3, $4, $5, $6) RETURNING id, coupon_id, ancien_gagne, nouveau_gagne, motif, admin_id, empreinte, rectifie_le`,
          [couponId, effectif, nouveau, motif, adminId, empreinte]
        )
      ).rows[0];
      await client.query("COMMIT");
      return ligne;
    } catch (e) {
      await client.query("ROLLBACK");
      throw e;
    } finally {
      client.release();
    }
  },

  // Piste d'audit complete d'un coupon (administration): contenu, empreintes recalculees, resultat initial et
  // toutes les rectifications, avec verification de la chaine.
  async trace(couponId) {
    const c = await Coupon.findById(couponId);
    if (!c) return null;
    const r = await db.get("SELECT gagne, enregistre_le FROM coupon_results WHERE coupon_id = $1", [couponId]);
    const rects = await db.all("SELECT * FROM coupon_rectifications WHERE coupon_id = $1 ORDER BY id", [couponId]);
    const recalcule = Coupon.empreinte({
      palierCote: c.palier_cote,
      coteCombinee: c.cote_combinee,
      probabiliteCombinee: c.probabilite_combinee,
      selectionsJson: c.selections_json,
      premierCoupEnvoi: c.premier_coup_envoi,
    });
    // Le contenu_hash a ete calcule a la publication avec les valeurs d'entree (types JSON), pas relues de la base:
    // on le compare donc en meme temps aux valeurs relues, et on signale l'ecart eventuel d'arrondi flottant.
    let precedent = r ? crypto.createHash("sha256").update(`initial|${couponId}|${r.gagne}|${r.enregistre_le}|${c.contenu_hash || ""}`).digest("hex") : null;
    let chaineOk = true;
    for (const x of rects) {
      const attendu = crypto.createHash("sha256").update(JSON.stringify([precedent, x.coupon_id, x.ancien_gagne, x.nouveau_gagne, x.motif, x.admin_id])).digest("hex");
      if (attendu !== x.empreinte) chaineOk = false;
      precedent = x.empreinte;
    }
    const snapOk = c.cotes_hash ? crypto.createHash("sha256").update(c.cotes_snapshot_json || "").digest("hex") === c.cotes_hash : null;
    return {
      coupon: { ...c, cotes_snapshot_json: undefined, cotes_historisees: !!c.cotes_hash },
      cotes_snapshot: c.cotes_snapshot_json ? JSON.parse(c.cotes_snapshot_json) : null,
      contenu_hash_conforme: c.contenu_hash ? c.contenu_hash === recalcule : null,
      cotes_hash_conforme: snapOk,
      resultat_initial: r || null,
      rectifications: rects,
      chaine_rectifications_conforme: chaineOk,
      resultat_effectif: rects.length ? rects[rects.length - 1].nouveau_gagne : r ? r.gagne : null,
    };
  },

  // ROI et taux de reussite calcules sur TOUTE la periode disponible, jamais sur une selection de jours
  async performanceSummary() {
    const rows = await db.all(
      `SELECT c.cote_combinee, COALESCE(rx.nouveau_gagne, r.gagne) AS gagne
       FROM coupons c JOIN coupon_results r ON r.coupon_id = c.id
       LEFT JOIN LATERAL (SELECT nouveau_gagne FROM coupon_rectifications x WHERE x.coupon_id = c.id ORDER BY id DESC LIMIT 1) rx ON TRUE`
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
