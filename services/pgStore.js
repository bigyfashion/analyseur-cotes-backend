// Magasin des compteurs de limites de debit dans Postgres: les compteurs survivent a un
// redemarrage et sont partages entre plusieurs instances du serveur. Interface "Store" de
// express-rate-limit v7. En cas d'erreur de base, on laisse passer (la requete echouerait de
// toute facon si la base est indisponible) et on le signale dans les journaux.
const db = require("../db");

class PgStore {
  constructor(prefixe) {
    this.prefixe = prefixe;
    this.localKeys = false;
  }
  init(options) {
    this.windowMs = options.windowMs;
  }
  cle(k) {
    return `${this.prefixe}:${k}`;
  }
  async increment(key) {
    try {
      const r = await db.get(
        `INSERT INTO rate_limits (key, hits, reset_at) VALUES ($1, 1, now() + make_interval(secs => $2))
         ON CONFLICT (key) DO UPDATE SET
           hits = CASE WHEN rate_limits.reset_at <= now() THEN 1 ELSE rate_limits.hits + 1 END,
           reset_at = CASE WHEN rate_limits.reset_at <= now() THEN now() + make_interval(secs => $2) ELSE rate_limits.reset_at END
         RETURNING hits, reset_at`,
        [this.cle(key), this.windowMs / 1000]
      );
      return { totalHits: r.hits, resetTime: new Date(r.reset_at) };
    } catch (e) {
      console.error(JSON.stringify({ niveau: "ALERTE", event: "limiteur_base_indisponible", message: String(e.message).slice(0, 120) }));
      return { totalHits: 1, resetTime: new Date(Date.now() + this.windowMs) };
    }
  }
  async decrement(key) {
    try {
      await db.query("UPDATE rate_limits SET hits = GREATEST(hits - 1, 0) WHERE key = $1", [this.cle(key)]);
    } catch {
      /* sans importance */
    }
  }
  async resetKey(key) {
    try {
      await db.query("DELETE FROM rate_limits WHERE key = $1", [this.cle(key)]);
    } catch {
      /* sans importance */
    }
  }
}

module.exports = PgStore;
