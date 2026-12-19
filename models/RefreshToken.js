const crypto = require("crypto");
const db = require("../db");

const DUREE_JOURS = 7;
const GRACE_SECONDES = 20; // deux onglets qui renouvellent en meme temps ne sont pas une attaque

const RefreshToken = {
  newJti: () => crypto.randomBytes(24).toString("hex"),

  // mfa: 1 si la session a passe le 2e facteur (conserve a chaque renouvellement)
  async create(jti, userId, mfa = 0) {
    await db.query(
      `INSERT INTO refresh_tokens (jti, user_id, expires_at, mfa)
       VALUES ($1, $2, to_char((now() AT TIME ZONE 'UTC') + make_interval(days => $3), 'YYYY-MM-DD HH24:MI:SS'), $4)`,
      [jti, userId, DUREE_JOURS, mfa ? 1 : 0]
    );
  },

  async find(jti) {
    return db.get(
      `SELECT jti, user_id, expires_at, used_at, mfa,
              (used_at IS NOT NULL AND used_at > to_char((now() AT TIME ZONE 'UTC') - make_interval(secs => $2), 'YYYY-MM-DD HH24:MI:SS')) AS dans_la_grace,
              (expires_at <= horodatage_utc()) AS expire
       FROM refresh_tokens WHERE jti = $1`,
      [jti, GRACE_SECONDES]
    );
  },

  // Marque le jeton comme utilise, une seule fois: renvoie false si quelqu'un l'a deja utilise.
  async consume(jti) {
    const r = await db.query("UPDATE refresh_tokens SET used_at = horodatage_utc() WHERE jti = $1 AND used_at IS NULL", [jti]);
    return r.rowCount === 1;
  },

  async revokeAllForUser(userId) {
    await db.query("DELETE FROM refresh_tokens WHERE user_id = $1", [userId]);
  },
};

module.exports = RefreshToken;
